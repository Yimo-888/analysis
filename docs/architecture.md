# Code and data flow

This Django project uses SQLite for the synthetic catalog and analysis results. Django templates render the pages. The browser loads Bootstrap, icons, fonts and Chart.js from external servers, so styling and charts need an internet connection.

## Project layout

| Location | Responsibility |
| --- | --- |
| [core/models.py](../core/models.py) | Products, daily sales and the latest analysis result for each product |
| [core/management/commands/](../core/management/commands/) | Generate the demo data or rerun the analysis |
| [core/services/metrics.py](../core/services/metrics.py) | Sales windows, sell-through, ROI and gross profit |
| [core/services/pricing.py](../core/services/pricing.py) | Synthetic cost tiers, pack sizes and prices |
| [core/services/run.py](../core/services/run.py) | Load sales and products, run each stage and persist the results |
| [analytics/](../analytics/) | v1 scores, Pareto comparisons, inventory metrics and profit rankings |
| [analytics2/](../analytics2/) | v2 ranking, category rules, catalog search and product details |
| [lifecycle/](../lifecycle/) | Six lifecycle tiers, clearance routes and discount calculations |
| [automation/](../automation/) | Listing variants and simulated posting jobs |
| [templates/](../templates/) | Shared layout and the pages for each app |
| [core/tests.py](../core/tests.py) | Calculation, ranking, routing and page tests |
| [catalyst/settings.py](../catalyst/settings.py) | Django configuration and debug settings |

## Reproduce the examples

Follow the [local setup](../README.md) in a fresh checkout. The generator uses a fixed random seed and dates relative to the day it runs. By default it creates 1,200 products and four example SKUs, including `DEMO-PHANTOM` and `DEMO-DOOMED`.

- [Dashboard](images/dashboard-v2.png) at `/analytics-v2/` shows category counts and the distribution of scores.
- [Comparison](images/v1-vs-v2.png) at `/analytics/#comparison` shows the v1 verdict, v2 category and lifecycle tier side by side.
- [Product detail](images/sku-detail.png) at `/analytics-v2/sku/DEMO-DOOMED/` shows the sales history, pack economics and clearance discount.
- `/lifecycle/clearance/` lists the products routed to a website discount or marketplace sale.
- `/automation/` displays generated listing jobs. The replay button animates the steps in the browser. It sends no marketplace requests.

## Refresh results

`python manage.py seed_demo` replaces the existing demo catalog, sales, analysis and simulated listings. Use it only with a disposable demo database. To regenerate the analysis for an existing catalog without replacing the source data, run the following command.

```bash
python manage.py run_analytics
```

The engine reads the sales history once, calculates the base metrics for each product, then runs v1, v2 and lifecycle rules in that order. v2 uses the Pareto flag from v1 in one of its classification rules. A database transaction replaces the previous `ProductStats` and `AnalyticsResult` rows. Simulated listings are generated separately during seeding.

## Check the project

The [test workflow](../.github/workflows/tests.yml) runs on pushes and pull requests. To run the checks locally after installing the dependencies, use the following commands.

```bash
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py collectstatic --noinput
python manage.py test
```

With `DEBUG` unset, the site redirects HTTP requests to HTTPS. Use `DEBUG=1 python manage.py runserver` for local HTTP. The tests use Django's test database and make secure requests to exercise the views with the default settings.

[Ranking and pricing rules](methodology.md) · [Back to the project](../README.md)
