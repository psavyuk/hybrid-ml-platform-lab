"""Cost comparison: cloud vs homelab for a workload of a given duration.

Cloud cost = (Spot $/hr) × hours.
Homelab cost = amortized hardware capex + power, per hour.

Outputs a JSON blob with the breakdown.
"""
from __future__ import annotations

import json

import click


# Spot price snapshot for common training instances (USD/hr, us-east-1, mid-2025).
# Replace with live AWS Pricing API lookups if you want freshness.
SPOT_SNAPSHOT = {
    "g6.xlarge":  0.484,
    "g6.2xlarge": 0.610,
    "g5.xlarge":  0.460,
    "g4dn.xlarge": 0.210,
    "p4d.24xlarge": 12.000,  # only realistic if you're doing real training
}


def homelab_amortized_per_hr(capex: float, years: float) -> float:
    """Capex / (years × 24 × 365). Assumes the box runs 24/7."""
    return capex / (years * 24 * 365)


def homelab_power_per_hr(watts: float, kwh_rate: float) -> float:
    return (watts / 1000.0) * kwh_rate


@click.command()
@click.option("--instance", default="g6.xlarge",
              type=click.Choice(sorted(SPOT_SNAPSHOT.keys())))
@click.option("--hours", type=float, required=True, help="Workload duration in hours.")
@click.option("--homelab-capex", type=float, default=1500.0,
              help="One-time hardware cost for the MS-A2 + storage + UPS, USD.")
@click.option("--homelab-watts", type=float, default=90.0,
              help="Average wall power draw of the MS-A2 in watts.")
@click.option("--kwh-rate", type=float, default=0.18,
              help="Electricity price in USD per kWh.")
@click.option("--homelab-amortization-years", type=float, default=3.0)
def main(instance, hours, homelab_capex, homelab_watts, kwh_rate, homelab_amortization_years):
    spot = SPOT_SNAPSHOT[instance]
    cloud_total = spot * hours

    amort = homelab_amortized_per_hr(homelab_capex, homelab_amortization_years)
    power = homelab_power_per_hr(homelab_watts, kwh_rate)
    home_per_hr = amort + power
    home_total = home_per_hr * hours

    result = {
        "workload_hours": hours,
        "cloud": {
            "instance": instance,
            "spot_per_hr": round(spot, 4),
            "total": round(cloud_total, 4),
        },
        "homelab": {
            "amortized_per_hr": round(amort, 4),
            "power_per_hr": round(power, 4),
            "total_per_hr": round(home_per_hr, 4),
            "total": round(home_total, 4),
        },
        "ratio_cloud_to_home": round(cloud_total / home_total, 2) if home_total > 0 else None,
        "assumptions": {
            "homelab_capex": homelab_capex,
            "homelab_watts": homelab_watts,
            "kwh_rate": kwh_rate,
            "amortization_years": homelab_amortization_years,
        },
    }
    click.echo(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
