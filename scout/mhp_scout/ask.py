"""Live demo: python -m mhp_scout.ask "question"   (or --pick 1..5 for a demo question)."""
import argparse
import os
import json
import sys
from datetime import datetime

from rich.console import Console
from rich.markdown import Markdown

from .config import OUT_DIR, ROLE_MAIN, shelved_reason

DEMO_QUESTIONS = [
    "What CY2027 Medicare outpatient payment rule changes affect MHP's imaging clinics?",
    "How do the CY2027 Medicare updates change payment for CT, MRI, and ultrasound services?",
    "What changed between the proposed and final CY2027 Medicare outpatient payment rules that matters for imaging?",
    "Are there pending or final changes to hospital outpatient department pricing for advanced imaging, such as site-neutral payment?",
    "Which public sources disagree on the size or timing of 2027 Medicare outpatient payment impacts, and which source governs?",
]


def main() -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="Scout live demo")
    ap.add_argument("question", nargs="?", help="research question")
    ap.add_argument("--pick", type=int, choices=range(1, 6), help="use demo question 1-5")
    ap.add_argument("--list", action="store_true", help="show the five demo questions")
    # DeepSeek models: US-based zero-data-retention (ZDR) hosts only, such as Amazon Bedrock,
    # Together AI, Fireworks AI. Never DeepSeek's own API (api.deepseek.com).
    ap.add_argument("--model", help='main model ref, e.g. "anthropic:claude-sonnet-5-5" or '
                                    '"together:deepseek-ai/DeepSeek-V4.1-Flash" (DeepSeek: US ZDR hosts only)')
    ap.add_argument("--minweb", action="store_true",
                    help="grade against the frozen mini web (shared/datasets/scout/minweb) instead of live search")
    a = ap.parse_args()
    if a.minweb:
        os.environ["SCOUT_SEARCH"] = "minweb"
    con = Console()
    if a.list or not (a.question or a.pick):
        for i, q in enumerate(DEMO_QUESTIONS, 1):
            con.print(f"[bold]{i}.[/] {q}")
        if not a.list:
            con.print('\nRun: python -m mhp_scout.ask --pick 1   or   python -m mhp_scout.ask "your question"')
        return
    why = shelved_reason(a.model or ROLE_MAIN)
    if why:
        con.print(why)
        sys.exit(2)
    from .pipeline import Research          # imported after the key check so startup is instant
    q = DEMO_QUESTIONS[a.pick - 1] if a.pick else a.question
    con.rule("[bold]Scout · Meridian Health Partners research assistant")
    con.print(f"[bold]Question:[/] {q}")
    t = datetime.now()

    def log(msg: str) -> None:
        con.print(f"[dim]{(datetime.now() - t).seconds:>3}s[/]  {msg}")

    r = Research(q, case_id="demo", log=log, model=a.model)
    con.print(f"[dim]Model {r.m_main} · planning {r.m_fast} · search {r.search_provider}[/]\n")
    result = r.run()
    OUT_DIR.mkdir(exist_ok=True)
    stem = OUT_DIR / f"briefing-{t:%Y%m%d-%H%M%S}"
    stem.with_suffix(".md").write_text(result["briefing_md"], encoding="utf-8")
    stem.with_suffix(".json").write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    con.rule()
    con.print(Markdown(result["briefing_md"]))
    con.rule()
    con.print(f"Saved: {stem.with_suffix('.md')}  and  .json   ·  cost ${result['cost_usd']:.3f}  ·  "
              f"{result['latency_ms'] / 1000:.0f} s  ·  status {result['status']}")


if __name__ == "__main__":
    main()
