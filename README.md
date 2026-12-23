# Inventory decisions for perishable goods

[![Django tests](https://github.com/Yimo-888/analysis/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/Yimo-888/analysis/actions/workflows/tests.yml)

This demo helps inventory teams decide what to restock, put on hold or discount.
It ranks products using sales, stock and costs, then explains each recommendation.

I reimplemented ideas from an inventory system I worked on in a previous role. This demo uses **synthetic data** and contains no company data.

## How v2 handles a stockout

In the default demo, `DEMO-PHANTOM` sold 425 packs over a year and now has none left.

- **v1** divided sales by current stock, using 1 when stock hit zero. The **425×** ratio made demand look strong, though the separate product score flagged this item for review.
- **v2** uses average stock and sales to measure sell-through (**87.63%**). With zero stock and no sales for 45 days, the item goes to **WATCH**. The team can pause purchasing and check availability.

![v1 and v2 decisions for three products, including DEMO-PHANTOM](docs/images/v1-vs-v2.png)

[View the v2 dashboard](docs/images/dashboard-v2.png) · [See how a 38% discount was calculated](docs/images/sku-detail.png)

The demo uses a simplified **six-tier lifecycle**. [Ranking and pricing rules](docs/methodology.md) · [Project layout](docs/architecture.md)

<details>
<summary><strong>Run locally and test</strong> · Python 3.11, Django and SQLite</summary>

Use a fresh checkout. `seed_demo` replaces the local demo data.

```bash
python3.11 -m venv .venv && source .venv/bin/activate
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py seed_demo
DEBUG=1 python manage.py runserver
```

Open [the dashboard](http://127.0.0.1:8000/analytics-v2/). Debug mode is off by default. Run tests with `python manage.py test`.

</details>

## Author · [Yimiao Yu](https://github.com/Yimo-888)

Earlier commits under "irenejfk" are also mine, made with my previous work account.
