from quantlab.strategies.pair_portfolio import SelectedPair
from studies.research_checks import (
    ENTRY_GRID,
    MIN_VOL,
    STOP_GRID,
    _positive_beta,
    _std_floor,
    markdown,
    runs,
    spec_of,
)
from studies.research_extended import VARIANTS


def _pair(beta: float = 1.0, std: float = 0.05) -> SelectedPair:
    return SelectedPair(a="A", b="B", group="g", pvalue=0.01, half_life=10.0, beta=beta, alpha=0.0, mean=0.0, std=std)


def test_the_plan_runs_each_rule_once_on_a_known_base():
    plan = runs()
    ids = [rid for rid, *_ in plan]
    assert len(ids) == len(set(ids)) == 33
    known = {v["id"] for v in VARIANTS}
    assert all(base in known for _, _, base, *_ in plan)
    assert [rid for rid, group, *_ in plan if group == "base"] == [v["id"] for v in VARIANTS]
    assert spec_of("eg_raw", method="ssd_eg")["method"] == "ssd_eg" and spec_of("eg_raw")["method"] == "engle_granger"


def test_the_run_ids_are_the_ones_the_page_looks_for():
    """web/src/components/research/RulesTab.tsx builds these ids from the protocol's grids."""
    ids = {rid for rid, *_ in runs()}
    for z in STOP_GRID:
        assert {f"eg_stop{z:g}", f"d_stop{z:g}"} <= ids
    for z in ENTRY_GRID:
        assert {f"eg_entry{round(z * 100)}", f"d_entry{round(z * 100)}"} <= ids
    for tag, key in (("eg", "engle_granger"), ("d", "distance")):
        for floor in MIN_VOL[key]:
            assert f"{tag}_minvol{round(floor * 1000)}" in ids


def test_the_pair_filters_keep_and_reject_as_named():
    assert _positive_beta(_pair(beta=0.4)) and not _positive_beta(_pair(beta=-0.2))
    assert _std_floor(0.03)(_pair(std=0.03)) and not _std_floor(0.03)(_pair(std=0.029))


def test_the_markdown_lists_every_run():
    run = {"id": "eg_raw", "group": "base", "sharpe_net": 0.04, "sharpe_net_ci": [-0.4, 0.5], "sharpe_at_29": -0.3,
           "trips": {"trips": 10, "converged": {"share": 0.2, "profitable_net": 1.0}}}
    text = markdown({"meta": {"trading_start": "2013-01-04", "trading_end": "2025-12-31"}, "runs": [run, {**run, "id": "x", "trips": {"trips": 0}}]})
    assert "| eg_raw | base | +0.04 | -0.40 to +0.50 | -0.30 | 10 | 20% | 100% |" in text
    assert "| x | base |" in text and "2 runs" in text
