"""Export product data from a saved catalog or product page to CSV."""

import argparse
import csv
import json
from html.parser import HTMLParser
from pathlib import Path


FIELDS = ("name", "sku", "price", "currency", "availability", "url")


class ProductMarkup(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.documents: list[object] = []
        self._block: list[str] | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "script" and (dict(attrs).get("type") or "").lower() == "application/ld+json":
            self._block = []

    def handle_data(self, data: str) -> None:
        if self._block is not None:
            self._block.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag != "script" or self._block is None:
            return
        try:
            self.documents.append(json.loads("".join(self._block)))
        except json.JSONDecodeError:
            pass
        self._block = None


def product_nodes(value):
    if isinstance(value, list):
        for item in value:
            yield from product_nodes(item)
    elif isinstance(value, dict):
        types = value.get("@type", [])
        if types == "Product" or isinstance(types, list) and "Product" in types:
            yield value
        else:
            for key in ("@graph", "mainEntity", "itemListElement", "item"):
                yield from product_nodes(value.get(key))


def extract_products(html: str) -> list[dict[str, str]]:
    parser = ProductMarkup()
    parser.feed(html)
    parser.close()
    rows = []
    for product in product_nodes(parser.documents):
        offers = product.get("offers")
        if isinstance(offers, list):
            offers = next((offer for offer in offers if isinstance(offer, dict)), {})
        offer = offers if isinstance(offers, dict) else {}
        values = (
            product.get("name"),
            product.get("sku"),
            offer.get("price", offer.get("lowPrice")),
            offer.get("priceCurrency"),
            offer.get("availability"),
            product.get("url") or offer.get("url"),
        )
        rows.append({
            field: str(value) if type(value) in (str, int, float) else ""
            for field, value in zip(FIELDS, values)
        })
    return rows


def main() -> None:
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("html", type=Path, help="Saved HTML page with Product JSON-LD")
    cli.add_argument("csv", type=Path, help="Output CSV path")
    args = cli.parse_args()
    if args.html.resolve() == args.csv.resolve():
        cli.error("Use a different path for the output CSV.")
    rows = extract_products(args.html.read_text(encoding="utf-8-sig"))
    if not rows:
        cli.error("No Product entries found in the page's JSON-LD.")
    with args.csv.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=FIELDS)
        writer.writeheader()
        for row in rows:
            # Keep leading spreadsheet formula characters in plain text cells.
            writer.writerow({
                key: "'" + value if value.lstrip().startswith(("=", "+", "-", "@")) else value
                for key, value in row.items()
            })


if __name__ == "__main__":
    main()
