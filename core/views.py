from django.shortcuts import render

from .models import AnalyticsResult, Product

# The four feature apps, described for the landing page.
APPS = [
    {
        "name": "Analytics v1", "badge": "", "url": "analytics:dashboard", "icon": "bi-graph-up",
        "tagline": "Compare the original score with the v2 stockout rule.",
        "blurb": "Explore sales, profit and ROI. See why current stock can give a "
                 "misleading picture of demand when a product sells out.",
        "color": "secondary",
    },
    {
        "name": "Analytics v2", "badge": "", "url": "analytics2:dashboard", "icon": "bi-bar-chart-line",
        "tagline": "The v2 approach reflects the design I used in my previous role.",
        "blurb": "Rank products by sales velocity, sell-through and ROI. Open a product "
                 "to see its category, recommended action and any clearance discount.",
        "color": "success",
    },
    {
        "name": "Automation", "badge": "", "url": "automation:overview", "icon": "bi-lightning-charge",
        "tagline": "Simulated marketplace listings.",
        "blurb": "Review generated product variants and track the status of each listing "
                 "in a simulated batch.",
        "color": "primary",
    },
    {
        "name": "Lifecycle", "badge": "", "url": "lifecycle:dashboard", "icon": "bi-arrow-repeat",
        "tagline": "A 6-tier state machine + clearance-pricing engine.",
        "blurb": "Routes each SKU through NEW → STAR → CORE → WATCH → LIQUIDATE → DISPOSE, and "
                 "computes a multi-factor clearance discount for aging, perishable stock.",
        "color": "info",
    },
]


def home(request):
    has_data = AnalyticsResult.objects.exists()
    ctx = {
        "apps": APPS,
        "has_data": has_data,
        "n_products": Product.objects.count(),
    }
    return render(request, "core/home.html", ctx)
