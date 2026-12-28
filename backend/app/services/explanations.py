"""Compose reviewed bilingual notes without accepting model-authored facts."""

import asyncio
import json
from datetime import date

from pydantic import BaseModel

from app.adapters.explanations import NOTICE, choose, hosted_budget

# Wording is paired so toggling language never changes the selected meaning.
COPY = {
    "benchmark": (
        (
            "This measures predictions on withheld historical observations, without a release.",
            "Yeh alag rakhe gaye purane observations ka test hai. Release nahi hua.",
        ),
        (
            "Balanced accuracy weighs both directions equally. Coverage measures how often intervals contained outcomes.",
            "Balanced accuracy dono disha ko barabar weight deti hai. Coverage batata hai ki kitne outcomes range mein the.",
        ),
    ),
    "forecast": (
        (
            "The range describes uncertainty. The estimate is conditional on past patterns.",
            "Range uncertainty dikhata hai. Estimate purane patterns par depend karta hai.",
        ),
        (
            "A probability is conditional on the model and horizon. An interval can miss during a regime change.",
            "Probability model aur period par depend karti hai. Market badle toh range galat ho sakti hai.",
        ),
    ),
    "comparison": (
        (
            "Compare the same dates and currency.",
            "Wahi dates aur currency compare karein.",
        ),
        (
            "Different corporate actions may distort unadjusted close comparisons.",
            "Corporate actions se unadjusted prices ka comparison badal sakta hai.",
        ),
    ),
    "fundamentals": (
        (
            "Net margin shows how much revenue remains as profit.",
            "Net margin dikhata hai ki revenue mein se kitna profit bacha.",
        ),
        (
            "Check the accounting basis before comparing margins or valuing future cash flows.",
            "Margins ya future cash flows compare karne se pehle accounting basis dekhein.",
        ),
    ),
    "news": (
        ("Headline tone is context only.", "Headline ka tone sirf context hai."),
        (
            "Opposing headlines can cancel in the aggregate score. Check issuer filings first.",
            "Opposite headlines ka score cancel ho sakta hai. Issuer filing pehle dekhein.",
        ),
    ),
    "stock": (
        (
            "A price change describes the period shown. It cannot tell us what happens next.",
            "Price ka badlav dikhaye gaye period ka hai. Aage kya hoga, ye pakka nahi hai.",
        ),
        (
            "Check the observation date. New information can change the picture, and even a high score can be wrong.",
            "Observation ki date dekhein. Nayi jaankari se tasveer badal sakti hai aur high score bhi galat ho sakta hai.",
        ),
    ),
    "risk": (
        (
            "Downside is an estimate of possible loss. Actual losses can be larger.",
            "Downside sambhavit nuksaan ka andaaza hai. Asli nuksaan zyada ho sakta hai.",
        ),
        (
            "A price gap can exceed a reference level. A loss estimate is not a ceiling.",
            "Price gap reference level ko paar kar sakta hai. Nuksaan ka andaaza uski seema nahi hai.",
        ),
    ),
    "funds": (
        (
            "A stock represents one company. A fund can spread exposure across holdings but still lose value.",
            "Stock ek company ka hissa hai. Fund risk baant sakta hai, par nuksaan phir bhi ho sakta hai.",
        ),
        (
            "Check overlapping holdings and fees. Two funds may depend on the same companies.",
            "Holdings ka overlap aur fees dekhein. Alag funds bhi wahi companies par nirbhar ho sakte hain.",
        ),
    ),
    "readiness": (
        (
            "Readiness checks financial resilience, not future performance.",
            "Readiness se financial taiyaari samajh aati hai, future performance nahi.",
        ),
        (
            "An emergency reserve helps cover surprises. A hypothetical limit does not predict what you can afford later.",
            "Emergency reserve achanak kharchon mein madad karta hai. Hypothetical limit se future capacity pakki nahi hoti.",
        ),
    ),
    "abstained": (
        (
            "There is not enough verified evidence for a conclusion. This is not a directional signal.",
            "Nateeje ke liye verified data kaafi nahi hai. Yeh direction ka signal nahi hai.",
        ),
        (
            "Check the stated limitation and source date. Missing evidence does not imply a gain or loss.",
            "Di gayi wajah aur source ki date dekhein. Data ki kami ka matlab faayda ya nuksaan nahi hai.",
        ),
    ),
}
STATUSES = {
    "RESEARCH_ONLY",
    "HISTORICAL",
    "DELAYED",
    "LIVE",
    "NSE_DELAYED",
    "HYPOTHETICAL",
    "DEMO",
    "UNAVAILABLE",
}


class Note(BaseModel):
    provider: str
    english: str
    hinglish: str
    abstained: bool
    disclaimer: str = NOTICE


def unavailable():
    return Note(
        provider="UNAVAILABLE",
        english="Verified explanation unavailable.",
        hinglish="Verified explanation abhi available nahi hai.",
        abstained=True,
    )


async def explain(request, topic, data) -> Note | None:
    if (
        not getattr(request.state, "uid", None)
        or request.query_params.get("explain") != "true"
    ):
        return None
    status = data.get("data_status")
    if status not in STATUSES or topic not in COPY:
        return None
    abstained = bool(data.get("abstained")) or status == "UNAVAILABLE"
    stamp = data.get("source_timestamp")
    if hosted_budget() and (
        abstained
        or status
        not in {"HISTORICAL", "LIVE", "DELAYED", "NSE_DELAYED", "RESEARCH_ONLY"}
        or topic not in {"stock", "risk", "forecast", "comparison", "news"}
        or not isinstance(stamp, date)
    ):
        return unavailable()
    subject = "abstained" if abstained else topic
    plain, context = COPY[subject]
    provider, choice = "Fallback", "abstain"
    if status != "DEMO" and (
        abstained or topic == "readiness" or isinstance(stamp, date)
    ):
        # Build from constants and categorical evidence only. Never serialize data,
        # source text, question, profile, database rows or free-form reason strings.
        facts = dict(
            topic=topic,
            data_status=status,
            abstained=abstained,
            plain=plain,
            context=context,
        )
        if (
            topic == "risk"
            and not abstained
            and data.get("risk_level") in ("Low risk", "Medium risk", "High risk")
        ):
            facts["risk_level"] = data["risk_level"]
        if data.get("detail") in ("beginner", "advanced"):
            facts["detail"] = data["detail"]
            evidence = data.get("evidence") or {}
            if topic == "forecast" and evidence.get("interval90"):
                low, high = evidence["interval90"]
                facts["range_crosses_zero"] = bool(low < 0 < high)
            if topic == "news" and evidence.get("tone"):
                tone = evidence["tone"]
                facts["mixed_tone"] = bool(tone["positive"] and tone["negative"])
        provider, choice = await choose(json.dumps(facts, ensure_ascii=False), status)
    if hosted_budget() and choice == "abstain":
        return unavailable()
    english, hinglish = {
        "plain": plain,
        "context": context,
        "abstain": (
            "I cannot provide an additional verified explanation.",
            "Main aur verified explanation nahi de sakta.",
        ),
    }[choice]
    return Note(
        provider=provider,
        english=english,
        hinglish=hinglish,
        abstained=abstained or choice == "abstain",
    )


def annotate(request, topic, data):
    if request.query_params.get("explain") == "true":
        note = asyncio.run(explain(request, topic, data))
        if note:
            data["explanation"] = note.model_dump()
    return data
