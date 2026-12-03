# n8n Workflows and Python Automation Portfolio

[Open the portfolio](https://riydzaki.github.io/automation-portfolio/) and try the lead validator in Russian or English. The demo shows the HTTP 200 and HTTP 400 paths and previews the Telegram message.

## Included Files

- `workflows/triage-inbound-leads-ai.json`: 13-node n8n inbound lead webhook workflow with pre-LLM JS schema validation, OpenAI `gpt-4o-mini` structured scoring, priority routing, Telegram sales alert, and HTTP 200/400/502 responses.
- `workflows/notify-telegram-on-error.json`: Error Trigger workflow that catches unhandled failures and sends the failed node name, error message, and execution URL to Telegram.
- `demos/playwright_booking_bot.py`: Isolated Playwright account contexts with per-account proxy, saved `storage_state`, and exponential retry backoff.
- `demos/catalog_parser.py`: Extracts product names, SKUs, prices and availability from Product JSON-LD in a saved HTML page and exports them to CSV.

Save a catalog or product page that contains Product JSON-LD as `catalog.html`, then run:

```bash
python demos/catalog_parser.py catalog.html products.csv
```

## Local Tests

```bash
python -m unittest discover -s tests -v
```
