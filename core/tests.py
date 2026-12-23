"""Tests spanning the pipeline: core metrics, each app's logic, and views."""
from datetime import date, timedelta

from django.test import TestCase

from analytics.models import ProductStats
from analytics.services import pareto_optimal_flags
from automation.models import Listing, PostingJob
from automation.services import VARIANTS_PER_PRODUCT, expand
from core.models import AnalyticsResult, DailySale, Product
from core.services import pricing
from core.services.metrics import compute_base_metrics, interp_factor
from core.services.run import run_engine
from lifecycle.services import discount_for, resolve_lifecycle


class PricingTests(TestCase):
    def test_expected_tier_is_monotonic(self):
        self.assertEqual(pricing.expected_tier(0.1), "T1")
        self.assertEqual(pricing.expected_tier(9.9), "T10")
        prev = -1
        for cpu in [0.1, 0.5, 1.5, 3.1, 5.0, 7.5, 9.5]:
            idx = pricing.tier_index(pricing.expected_tier(cpu))
            self.assertGreaterEqual(idx, prev)
            prev = idx

    def test_price_size_ordered(self):
        self.assertLess(pricing.price("T5", "S"), pricing.price("T5", "2XL"))
        self.assertLess(pricing.price("T5", "2XL"), pricing.price("T5", "BULK"))


class ListingFanoutTests(TestCase):
    def test_expand_yields_unique_full_grid(self):
        p = Product.objects.create(sku="SKU-0001", name="Product 0001", brand="Vendor 01",
                                   cost_per_unit=2.0, max_size="S")
        variants = list(expand(p))
        self.assertEqual(len(variants), VARIANTS_PER_PRODUCT)
        skus = [v[0] for v in variants]
        self.assertEqual(len(set(skus)), len(skus))           # unique
        self.assertTrue(all(s.startswith(p.sku) for s in skus))

    def test_job_progress_counts(self):
        job = PostingJob.objects.create(name="J", status=PostingJob.PROCESSING,
                                        created_on=date(2026, 1, 1))
        p = Product.objects.create(sku="SKU-0002", name="Product 0002", brand="B", cost_per_unit=1.0)
        for i, (vsku, vt, sz, title) in enumerate(expand(p)):
            st = Listing.POSTED if i < 6 else (Listing.FAILED if i == 7 else Listing.PENDING)
            Listing.objects.create(job=job, base_product=p, variant_sku=vsku, variant_type=vt,
                                   size=sz, title=title, status=st)
        self.assertEqual(job.total, VARIANTS_PER_PRODUCT)
        self.assertEqual(job.posted, 6)
        self.assertEqual(job.failed, 1)
        self.assertEqual(job.progress_pct, round(100 * 6 / VARIANTS_PER_PRODUCT))


class DiscountTests(TestCase):
    def _m(self, rank, age, doi):
        return {"portfolio_rank": rank, "shelf_age": age, "days_of_inventory": doi}

    def test_discount_band_and_monotonicity(self):
        low = discount_for(self._m(10, 0, 0), catalog_size=100)
        high = discount_for(self._m(99, 500, 800), catalog_size=100)
        self.assertGreaterEqual(low, 5)
        self.assertLessEqual(high, 40)
        self.assertGreater(high, low)

    def test_interp_factor_clamps(self):
        bps = [(100, 0), (200, 10), (300, 20)]
        self.assertEqual(interp_factor(50, bps), 0)
        self.assertEqual(interp_factor(400, bps), 20)
        self.assertEqual(interp_factor(150, bps), 5)

    def test_clearance_rounds_weighted_factors(self):
        # Last rank, 395 days old, 999 days of inventory: 10 + 9 + 6.78 + 12.
        self.assertEqual(discount_for(self._m(100, 395, 999), catalog_size=100), 38)


class RoutingTests(TestCase):
    def test_sealed_dispose_candidate_rescued_to_marketplace(self):
        m = {"shelf_age": None, "open_qty": 0, "sealed_qty": 10}
        self.assertEqual(resolve_lifecycle("Dispose Candidate", m), ("LIQUIDATE", "MARKETPLACE"))

    def test_aging_open_stock_liquidates(self):
        m = {"shelf_age": 400, "open_qty": 20, "sealed_qty": 0}
        self.assertEqual(resolve_lifecycle("Liquidate Candidate", m), ("LIQUIDATE", "WEBSITE_DISCOUNT"))


class ParetoTests(TestCase):
    def test_dominated_point_excluded(self):
        pts = [(1.0, 0.2, 0.5), (0.2, 1.0, 0.5), (0.4, 0.1, 0.1)]
        flags = pareto_optimal_flags(pts)
        self.assertTrue(flags[0])
        self.assertTrue(flags[1])
        self.assertFalse(flags[2])


class PhantomStockoutTests(TestCase):
    def test_stockout_comparison_and_watch_decision(self):
        today = date(2026, 1, 1)
        p = Product.objects.create(sku="DEMO-PHANTOM", name="Stockout", brand="B",
                                   current_inventory=0, avg_window_inventory=50, cost_per_unit=3)
        DailySale.objects.create(product=p, date=today - timedelta(days=45), units=40)
        run_engine(today)
        self.assertEqual(p.result.lifecycle_tier, "WATCH")
        self.assertEqual(p.result.discount_pct, 0)
        comparison = self.client.get("/analytics/", secure=True)
        self.assertContains(comparison, "40.00×")
        self.assertContains(comparison, "44.44%")
        self.assertContains(comparison, "Slow Mover/Watch")
        for url in ["/analytics-v2/", "/analytics-v2/catalog/"]:
            response = self.client.get(url, secure=True)
            self.assertContains(response, "Synthetic data")
            self.assertContains(response, ">40.00</td>")  # 40 packs on one selling day

    def test_grounded_str_does_not_explode_when_oos(self):
        today = date(2026, 1, 1)
        p = {"sku": "X", "current_inventory": 0, "avg_window_inventory": 50,
             "cost_per_unit": 3.0, "max_size": "S",
             "open_qty": 0, "sealed_qty": 0, "is_new": False, "opened_date": None}
        sales = {today - timedelta(days=120 + i): 1 for i in range(40)}
        m = compute_base_metrics(p, sales, today)
        self.assertGreater(m["naive_sell_through"], 5)
        self.assertLess(m["sell_through_rate"], 1.0)


class ProfitTests(TestCase):
    today = date(2026, 1, 1)

    def product(self, sku, sales, size="M", cost=2):
        product = Product.objects.create(
            sku=sku, name=sku, brand="B", cost_per_unit=cost, max_size=size)
        for days_ago, units in sales:
            DailySale.objects.create(
                product=product, date=self.today - timedelta(days=days_ago), units=units)
        return product

    def test_profit_uses_pack_margin_and_sales_in_the_last_year(self):
        product = self.product("PACK", [(0, 4), (364, 3), (365, 100)])
        run_engine(self.today)
        # T5, size M sells for $13.44 and contains two $2 units.
        self.assertEqual(product.v1stats.total_profit, 66.08)  # 7 × (13.44 - 4)
        self.assertEqual(product.v1stats.profit_per_day, 33.04)  # two selling days
        self.assertEqual(product.v1stats.roi_pct, 236)
        detail = self.client.get("/analytics/product/PACK/", secure=True).json()
        self.assertEqual(detail["metrics"]["profit_per_day"], 33.04)
        page = self.client.get("/analytics-v2/sku/PACK/", secure=True)
        self.assertContains(page, "7 packs sold")
        self.assertContains(page, "$66.08")

    def test_daily_profit_rounds_exact_half_cents_to_even(self):
        up = self.product("UP", [(1, 1), (2, 2)], size="S", cost="2.07")
        down = self.product("DOWN", [(1, 1), (2, 4)], size="S", cost="2.03")
        run_engine(self.today)
        self.assertEqual(up.v1stats.profit_per_day, 11.30)  # 22.59 / 2
        self.assertEqual(down.v1stats.profit_per_day, 18.92)  # 37.85 / 2

    def test_no_sales_means_zero_profit(self):
        product = self.product("IDLE", [])
        run_engine(self.today)
        self.assertEqual(product.v1stats.total_profit, 0)
        self.assertEqual(product.v1stats.profit_per_day, 0)

    def test_identical_sales_and_costs_give_identical_profit_across_ids(self):
        a = self.product("FIRST", [(0, 3)])
        b = self.product("SECOND", [(0, 3)])
        run_engine(self.today)
        self.assertEqual(a.v1stats.total_profit, b.v1stats.total_profit)
        self.assertEqual(a.v1stats.profit_per_day, b.v1stats.profit_per_day)

    def test_profit_chart_and_table_rank_by_total_profit(self):
        # The smaller pack sells more units than PACK-11 but earns less.
        self.product("SMALL", [(0, 13)], size="S")  # 13 × $7.60 = $98.80
        for units in range(1, 13):
            self.product(f"PACK-{units}", [(0, units)])
        run_engine(self.today)
        response = self.client.get("/analytics/?sort=profit", secure=True)
        expected = [(f"PACK-{n}", round(9.44 * n, 2)) for n in range(12, 0, -1)]
        expected.insert(2, ("SMALL", 98.80))
        chart = response.context["top_profit"]
        self.assertEqual([(row["label"], row["value"]) for row in chart], expected[:12])
        table = response.context["table"]
        self.assertEqual([(row.product.sku, row.total_profit) for row in table], expected)


class EngineRunTests(TestCase):
    def setUp(self):
        today = date(2026, 1, 1)
        for i in range(20):
            p = Product.objects.create(
                sku=f"SKU-{i:04d}", name=f"Product {i:04d}", brand="B", cost_per_unit=1.0 + i * 0.3,
                max_size="S", current_inventory=10, avg_window_inventory=20,
                open_qty=10, sealed_qty=0, opened_date=today - timedelta(days=100))
            for d in range(0, 60, 2):
                DailySale.objects.create(product=p, date=today - timedelta(days=d), units=(i % 3) + 1)

    def test_run_writes_dense_ranks_and_v1_stats(self):
        summary = run_engine(run_date=date(2026, 1, 1))
        self.assertEqual(summary["products"], 20)
        self.assertEqual(AnalyticsResult.objects.count(), 20)
        self.assertEqual(ProductStats.objects.count(), 20)
        ranks = sorted(AnalyticsResult.objects.values_list("portfolio_rank", flat=True))
        self.assertEqual(ranks, list(range(1, 21)))
        s = ProductStats.objects.first()
        self.assertGreaterEqual(s.reorder_point, 0)
        self.assertIn(s.status, {"Optimal", "Optimize"})


class ViewSmokeTests(TestCase):
    def setUp(self):
        today = date(2026, 1, 1)
        for i in range(15):
            p = Product.objects.create(
                sku=f"SKU-{i:04d}", name=f"Product {i:04d}", brand="B", cost_per_unit=2.0, max_size="S",
                current_inventory=5, avg_window_inventory=10, open_qty=5, sealed_qty=0,
                opened_date=today - timedelta(days=400))
            for d in range(0, 30, 3):
                DailySale.objects.create(product=p, date=today - timedelta(days=d), units=1)
        run_engine(run_date=today)
        job = PostingJob.objects.create(name="Job", status=PostingJob.COMPLETED, created_on=today)
        base = Product.objects.first()
        for vsku, vt, sz, title in expand(base):
            Listing.objects.create(job=job, base_product=base, variant_sku=vsku, variant_type=vt,
                                   size=sz, title=title, status=Listing.POSTED, posted_on=today)
        self.job_pk = job.pk

    def test_listing_demo_reports_sample_counts_without_claiming_throughput(self):
        page = self.client.get("/automation/", secure=True)
        self.assertContains(page, "Replay listing simulation")
        self.assertNotContains(page, "Throughput")
        self.assertEqual(page.context["n_base"], 1)
        self.assertEqual(page.context["catalog_size"], 15)
        self.assertEqual(len(page.context["jobs"]), 1)

    def test_every_app_page_loads(self):
        urls = ["/", "/analytics/", "/analytics-v2/", "/analytics-v2/catalog/",
                "/automation/", f"/automation/jobs/{self.job_pk}/",
                "/lifecycle/", "/lifecycle/clearance/"]
        for url in urls:
            self.assertEqual(self.client.get(url, secure=True).status_code, 200, url)
        sku = Product.objects.first().sku
        self.assertEqual(self.client.get(f"/analytics-v2/sku/{sku}/", secure=True).status_code, 200)
        resp = self.client.get(f"/analytics/product/{sku}/", secure=True)
        self.assertEqual(resp.status_code, 200)
        self.assertIn("metrics", resp.json())
