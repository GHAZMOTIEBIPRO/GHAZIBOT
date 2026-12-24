import argparse
from .research_suite import run_suite
import json
from pathlib import Path
from .integration import run_market,run_options
from .ml_engine import fit
from .model_compare import compare
from .output_adapter import save_private,public_status

def main():
    p=argparse.ArgumentParser()
    p.add_argument("--input")
    p.add_argument("--training")
    p.add_argument("--research")
    p.add_argument("--output",required=True)
    args=p.parse_args()

    result={"status":public_status()}

    if args.input:
        data=json.loads(
            Path(args.input).read_text()
        )
        result["market"]=run_market(
            data.get("quotes",[]),
            data.get("histories",{})
        )
        result["options"]=run_options(
            data.get("options",[])
        )

    if args.training:
        rows=json.loads(
            Path(args.training).read_text()
        )
        result["learning"]=fit(rows)
        result["model_comparison"]=compare(rows)

    if args.research:
        research_data = json.loads(
            Path(args.research).read_text()
        )
        result["research_suite"] = run_suite(
            research_data
        )

    save_private(result,args.output)
    print("PRIVATE OUTPUT SAVED")
    print("NO LIVE ORDERS")

if __name__=="__main__":
    main()
