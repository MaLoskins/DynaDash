"""Claude API integration: dashboard HTML template generation."""
import json
import os
import time

import anthropic
import pandas as pd
from flask import current_app

from ..models import Dataset
from ..utils import sanitize_dashboard_html

_SYSTEM = (
    "You are a data-visualization engineer. Return a complete, self-contained HTML document "
    "(no markdown fences, no commentary) whose JavaScript reads rows from the global "
    "`window.dynadashData` array. Use Chart.js via CDN, plus embedded CSS/JS. Include 3-5 "
    "complementary charts, a KPI row, and basic filters. The document must render cleanly "
    "inside a sandboxed iframe."
)


class ClaudeClient:
    def __init__(self):
        self.client = None
        self.api_key = None
        self.model_name = 'claude-sonnet-4-6'
        self.max_retries = 3
        self.retry_delay = 5
        self.max_tokens = 15000
        self.temperature = 0.7

    def init_app(self, app):
        self.api_key = app.config.get('ANTHROPIC_API_KEY')
        self.model_name = app.config.get('ANTHROPIC_MODEL_NAME', self.model_name)
        if not self.api_key:
            app.logger.warning("ANTHROPIC_API_KEY not configured; dashboard generation disabled.")

    def _client(self):
        if self.client is None:
            if not self.api_key:
                raise RuntimeError("Anthropic API key not configured")
            self.client = anthropic.Anthropic(api_key=self.api_key)
        return self.client

    def _column_summary(self, dataset, sample_rows=2000):
        """Schema + lightweight stats from a row sample. Raw data is never sent to Claude."""
        path = dataset.file_path
        if not os.path.exists(path):
            raise FileNotFoundError(path)

        if dataset.file_type == 'csv':
            df = pd.read_csv(path, nrows=sample_rows, encoding_errors='replace', low_memory=False)
        else:
            df = pd.read_json(path).head(sample_rows)

        cols = {}
        for name in df.columns:
            s = df[name]
            info = {'dtype': str(s.dtype)}
            if pd.api.types.is_numeric_dtype(s):
                info.update(
                    min=float(s.min()) if pd.notna(s.min()) else None,
                    max=float(s.max()) if pd.notna(s.max()) else None,
                    mean=float(s.mean()) if pd.notna(s.mean()) else None,
                )
            else:
                uniq = int(s.nunique(dropna=True))
                info['unique'] = uniq
                if uniq and uniq <= 10:
                    info['top'] = s.value_counts().head(5).to_dict()
            cols[str(name)] = info
        return cols

    def _prompt(self, dataset, title, description, cols):
        return (
            f"# Dashboard\nTitle: {title}\nDescription: {description or '(none)'}\n\n"
            f"# Dataset\nFilename: {dataset.original_filename}\nRows: {dataset.n_rows}  "
            f"Columns: {dataset.n_columns}\nSchema: {json.dumps(cols, default=str)}\n\n"
            "# Contract\n"
            "- Read data strictly from window.dynadashData (array of row objects).\n"
            "- Perform any type coercion inside the JS (Number(), new Date(), etc).\n"
            "- Include Chart.js via https://cdn.jsdelivr.net/npm/chart.js.\n"
            "- Produce ONLY the HTML document, starting with <!DOCTYPE html>."
        )

    def generate_dashboard(self, dataset_id, title, description=''):
        dataset = Dataset.query.get_or_404(dataset_id)
        cols = self._column_summary(dataset)
        prompt = self._prompt(dataset, title, description, cols)
        client = self._client()

        last_err = None
        for attempt in range(self.max_retries):
            try:
                resp = client.messages.create(
                    model=self.model_name,
                    max_tokens=self.max_tokens,
                    temperature=self.temperature,
                    system=_SYSTEM,
                    messages=[{"role": "user", "content": prompt}],
                )
                text = next(
                    (b.text for b in (resp.content or []) if getattr(b, 'type', None) == 'text'),
                    None,
                )
                if not text:
                    raise ValueError("Empty response from Claude")
                return sanitize_dashboard_html(text)

            except anthropic.RateLimitError as exc:
                last_err = exc
                time.sleep(self.retry_delay * (attempt + 1) * 2)
            except anthropic.APIError as exc:
                last_err = exc
                current_app.logger.warning("Claude API error (attempt %d): %s", attempt + 1, exc)
                time.sleep(self.retry_delay * (attempt + 1))
            except Exception as exc:
                last_err = exc
                current_app.logger.error("Claude request failed: %s", exc, exc_info=True)
                time.sleep(self.retry_delay)

        raise RuntimeError(f"Claude generation failed after {self.max_retries} attempts: {last_err}")
