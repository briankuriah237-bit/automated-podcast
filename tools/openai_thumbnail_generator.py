"""Explicitly approved, single-image OpenAI thumbnail generation."""
from __future__ import annotations
import argparse, base64, json, os, time
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

API_URL = "https://api.openai.com/v1/images/generations"
MODEL = "gpt-image-2.6-flare"
MAX_CONFIGURED_BUDGET_TARGET_USD = 0.05

def generate_thumbnail(concept_path: Path, output_path: Path, *, api_key: str | None = None,
                       approved: bool | None = None, budget_usd: float | None = None) -> dict:
    key = api_key if api_key is not None else os.getenv("OPENAI_API_KEY", "")
    allowed = approved if approved is not None else os.getenv("OPENAI_THUMBNAIL_GENERATION_APPROVED", "").lower() in {"1","true","yes","on"}
    budget = budget_usd if budget_usd is not None else float(os.getenv("OPENAI_IMAGE_BUDGET_USD", "0.05"))
    if not allowed:
        return {"status":"blocked_approval_required","error":"Explicitly approve one thumbnail generation for this run."}
    if not key:
        return {"status":"blocked_missing_api_key","error":"OPENAI_API_KEY is not configured."}
    if budget <= 0 or budget > MAX_CONFIGURED_BUDGET_TARGET_USD:
        return {"status":"blocked_image_budget","error":"Image budget must be greater than zero and no more than 0.05 USD."}
    data = json.loads(Path(concept_path).read_text(encoding="utf-8"))
    concepts = data.get("concepts") or []
    selected_id = data.get("recommended_concept_id")
    selected = next((x for x in concepts if isinstance(x,dict) and x.get("concept_id")==selected_id),None)
    if selected is None and concepts:
        selected = next((x for x in concepts if isinstance(x,dict)),None)
    prompt = str((selected or {}).get("generation_prompt") or "").strip()
    if not prompt:
        return {"status":"blocked_no_generation_prompt","error":"No usable generation_prompt in the thumbnail concept file."}
    guarded_prompt = (
        "Create an original 16:9 YouTube documentary thumbnail. The image must be truthful to the story. "
        "Do not reproduce any competitor's exact composition, artwork, face treatment, logo, text or signature design. "
        "Avoid fake documents, invented quotes, fabricated evidence, misleading event depictions or extra words. "
        + prompt[:7000]
    )
    body = {"model":MODEL,"prompt":guarded_prompt,"size":"1536x864",
            "quality":"low","output_format":"jpeg","n":1}
    request = Request(API_URL,data=json.dumps(body).encode("utf-8"),headers={
        "Authorization":"Bearer "+key,"Content-Type":"application/json","Accept":"application/json"
    },method="POST")
    started=time.monotonic()
    try:
        with urlopen(request,timeout=240) as response:
            payload=json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        try:
            err=json.loads(exc.read().decode("utf-8",errors="replace"))
            message=(err.get("error") or {}).get("message") or str(err)
        except Exception:
            message=str(exc)
        return {"status":"api_error","http_status":exc.code,"error":str(message)[:700]}
    except (URLError,TimeoutError,OSError,json.JSONDecodeError) as exc:
        return {"status":"transport_error","error":f"{type(exc).__name__}: {str(exc)[:500]}"}
    rows=payload.get("data") or []
    encoded=rows[0].get("b64_json") if rows and isinstance(rows[0],dict) else None
    if not encoded:
        return {"status":"invalid_image_response","error":"OpenAI did not return image bytes."}
    try:
        image_bytes=base64.b64decode(encoded,validate=True)
    except (ValueError,TypeError) as exc:
        return {"status":"invalid_image_response","error":f"Image base64 could not be decoded: {exc}"}
    if not image_bytes.startswith(b"\xff\xd8\xff"):
        return {"status":"invalid_image_response","error":"The returned data is not a JPEG image."}
    output_path=Path(output_path); output_path.parent.mkdir(parents=True,exist_ok=True)
    temporary=output_path.with_suffix(output_path.suffix+".tmp")
    temporary.write_bytes(image_bytes); temporary.replace(output_path)
    usage=payload.get("usage") or {}
    input_tokens=int(usage.get("input_tokens") or 0); output_tokens=int(usage.get("output_tokens") or 0)
    estimated=round(input_tokens*5/1_000_000 + output_tokens*30/1_000_000,6) if usage else None
    report={
        "status":"completed","model":MODEL,"selected_concept_id":(selected or {}).get("concept_id"),
        "output_path":str(output_path),"format":"jpeg","size":"1536x864","quality":"low",
        "actual_api_usage":usage,"estimated_cost_usd_from_usage":estimated,
        "configured_budget_target_usd":budget,"elapsed_seconds":round(time.monotonic()-started,2),
        "image_bytes":len(image_bytes),"api_response_id":payload.get("id"),
        "note":"One thumbnail generated. The configured budget is a target setting, not a hard billing cap; actual cost is determined by API usage and can exceed the target. Review accuracy, wording, rights and mobile readability before publishing.",
    }
    output_path.with_suffix(".generation.json").write_text(json.dumps(report,indent=2),encoding="utf-8")
    return report

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--concept",type=Path,required=True)
    parser.add_argument("--output",type=Path,required=True)
    args=parser.parse_args()
    result=generate_thumbnail(args.concept,args.output)
    print(json.dumps(result,indent=2))
    return 0 if result.get("status")=="completed" else 2

if __name__=="__main__": raise SystemExit(main())
