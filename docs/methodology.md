# How the demo makes inventory decisions

The examples below use the default `seed_demo` catalog. Changing the sample size can change sales histories, ranks and recommendations. All quantities, costs and prices are synthetic.

## Sales, gross profit and ROI

[Base metrics](../core/services/metrics.py) count packs sold over 365 days, including the run date. One sale of a bulk pack counts as one pack. The [price table](../core/services/pricing.py) assigns a tier from the cost per unit and a selling price from the tier and pack size.

```text
pack cost            = cost per unit × units per pack
gross profit         = packs sold × (pack price − pack cost)
profit / selling day = gross profit ÷ days with positive sales
ROI                  = (pack price − pack cost) ÷ pack cost
```

A product with no sales has zero gross profit and zero profit per selling day. Daily profit rounds to the nearest cent, with exact ties going to the even cent. ROI measures the return on pack cost and defaults to zero for zero cost. The profit chart sorts by total gross profit and shows the top 12.

For [DEMO-DOOMED](images/sku-detail.png), a bulk pack costs 32 × $4.50 = $144.00 and sells for $151.20. Selling 16 packs gives **$115.20 in gross profit** and a **5% ROI**. This calculation uses the model price before any recommended markdown. It excludes fees, shipping and overhead.

## Why the two versions disagree

[Analytics v1](../analytics/services.py) scores weighted daily sales (20%), total gross profit (50%) and ROI (30%). It also identifies products on the Pareto frontier. A product is on that frontier if no other product matches or exceeds all three metrics while beating at least one.

The original sell-through ratio is a separate comparison metric. In the [stockout example](images/v1-vs-v2.png), `DEMO-PHANTOM` sold 425 packs, averaged 60 packs in inventory and has zero packs left.

| Measure | Formula | Result |
| --- | --- | --- |
| v1 snapshot ratio | sold ÷ max(current stock, 1) | 425 ÷ 1 = 425× |
| v2 sell-through | sold ÷ (sold + average inventory) | 425 ÷ 485 = 87.63% |

v1 gave this product “Needs optimization.” The ratio alone could mislead a reader about current demand. v2 bounds the rate between 0 and 100% and returns zero if the denominator is zero. It also checks for stockouts during classification. This product had no sales for 45 days, so v2 put it on **WATCH** and paused purchasing.

## Ranking and classification

[Analytics v2](../analytics2/services.py) scales each metric across the catalog to a value between 0 and 1. If every product has the same value for a metric, its contribution is zero.

```text
scale(x) = (x − catalog minimum) ÷ (catalog maximum − catalog minimum)
velocity = packs sold ÷ days with positive sales
score    = 0.40 × scale(velocity) + 0.30 × scale(sell-through) + 0.30 × scale(ROI)
```

The engine rounds scores to four decimal places and ranks them highest first. Velocity is zero when a product has no sales. These weights are design choices for the demo.

The engine applies the following rules in order. The first matching rule determines the category.

| Condition | Category |
| --- | --- |
| Rank number exceeds round(0.65 × catalog size), inventory value above the 65th percentile | Liquidate Candidate |
| Any other product beyond that rank boundary | Dispose Candidate |
| New product with an above-median score | New High Performer |
| Out of stock and more than 30 days since the last sale | Slow Mover/Watch |
| Sell-through above the 75th percentile and ROI above the median | High-Demand Rare Item |
| On the v1 Pareto frontier | Core Portfolio |
| In stock, sell-through below the 25th percentile and weighted daily sales below the median | Slow Mover |
| All remaining products | Standard |

In the default run, `DEMO-PHANTOM` ranks 456th of 1,204. It falls within the first 783 products and is an existing item, so it reaches the stockout check. A lower-ranked product can reach a clearance or disposal review first.

## Six lifecycle tiers

The [lifecycle rules](../lifecycle/services.py) map eight categories to six possible actions. Products can enter a tier directly.

| Tier | Action |
| --- | --- |
| NEW | Give a promising new item time to establish a sales history. |
| STAR | Prioritize replenishment and keep the full price. |
| CORE | Keep the product in the regular assortment. |
| WATCH | Pause purchasing and review the stock position. |
| LIQUIDATE | Clear stock through a website discount or marketplace listing. |
| DISPOSE | Recommend a write-off. |

For a **Liquidate Candidate**, opened stock older than 365 days gets a website discount. Other opened stock stays on WATCH. Sealed-only stock goes to the marketplace. Empty stock stays on WATCH.

For a **Dispose Candidate**, opened stock older than 540 days leads to a write-off. Otherwise, any sealed stock takes priority for the marketplace. Remaining opened stock gets a website discount. With no stock left, the tier is DISPOSE.

## Website clearance discount

Weighted daily sales average each time window over all its calendar days, including zero-sale days. The weights are 50% for the last 60 days, 30% for the preceding 120 and 20% for the preceding 185.

```text
days of inventory = current stock ÷ weighted daily sales
rank ratio        = rank number ÷ catalog size
discount (%)      = 10 + 0.30 × rank factor + 0.30 × age factor + 0.40 × overstock factor
```

The pipeline caps days of inventory at 999 and uses 999 when the sales rate is zero. Each input maps to a factor by linear interpolation. Values outside the table take the nearest endpoint.

| Input | Factor 0 | Factor 10 | Factor 20 | Factor 30 |
| --- | ---: | ---: | ---: | ---: |
| Rank ratio | 60% | 75% | 90% | 100% |
| Days since opening | 120 | 240 | 365 | 480 |
| Days of inventory | 120 | 240 | 480 | 720 |

The engine rounds each weighted contribution to two decimal places, limits the total to 5–40% and rounds to a whole percentage. With these nonnegative factors the lowest website discount is 10%. Other routes receive no website discount.

For `DEMO-DOOMED`, last place adds 9 points, 395 days since opening add 6.78 and 999 days of inventory add 12. The total is 10 + 9 + 6.78 + 12 = 37.78, which rounds to **38% off**. The rule has no cost floor, so a clearance price can fall below cost.

[Back to the project](../README.md) · [Code and data flow](architecture.md)
