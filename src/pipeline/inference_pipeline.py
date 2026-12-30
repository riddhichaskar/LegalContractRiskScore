import os
import re
from pathlib import Path
import torch
from transformers import AutoTokenizer, AutoModelForSequenceClassification


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_MODEL_PATH = str(REPO_ROOT / "models" / "clause-type-bert")


# -------------------------
# CLAUSE TYPE MAP
# -------------------------
type_map = {
    0: "PAYMENT",
    1: "PENALTY",
    2: "LIABILITY",
    3: "TERMINATION",
    4: "CONFIDENTIALITY",
    5: "INTELLECTUAL_PROPERTY",
    6: "SERVICE",
    7: "USAGE",
    8: "WARRANTY",
    9: "GENERAL"
}


# -------------------------
# TYPE → RISK MAPPING
# -------------------------
TYPE_TO_RISK = {
    "PENALTY": ("HIGH", "Penalty or financial charge"),
    "LIABILITY": ("HIGH", "Liability limitation clause"),
    "WARRANTY": ("HIGH", "Warranty disclaimer"),

    "PAYMENT": ("MEDIUM", "Payment obligation"),
    "TERMINATION": ("MEDIUM", "Termination condition"),
    "SERVICE": ("MEDIUM", "Service condition"),
    "USAGE": ("MEDIUM", "Usage restriction"),

    "CONFIDENTIALITY": ("LOW", "Confidentiality clause"),
    "INTELLECTUAL_PROPERTY": ("LOW", "Intellectual property clause"),
    "GENERAL": ("LOW", "General clause")
}


# -------------------------
# CLEAN TEXT
# -------------------------
def clean_text(text):
    text = re.sub(r'([a-zA-Z])(\d+\.)', r'\1 \2', text)
    text = re.sub(r'([a-z])([A-Z])', r'\1 \2', text)
    text = re.sub(r'\s+', ' ', text)
    return text.strip()


# -------------------------
# IMPROVED CLAUSE SPLITTING (CRITICAL FIX)
# -------------------------
def extract_clauses(text):
    parts = re.split(r'\n|\d+\.', text)

    clauses = []

    for part in parts:
        sentences = re.split(r'(?<=[.!?])\s+', part)

        for s in sentences:
            s = s.strip()

            if len(s) > 40:
                clauses.append(s)

    return clauses


# -------------------------
# MODEL + LIGHT RULE REFINEMENT
# -------------------------
class RiskPredictor:
    def __init__(self, model_path=None):
        resolved_path = model_path or os.environ.get("MODEL_PATH") or DEFAULT_MODEL_PATH
        tokenizer_path = os.environ.get("TOKENIZER_PATH") or "bert-base-uncased"

        is_explicit_local = (
            resolved_path == DEFAULT_MODEL_PATH
            or os.path.isabs(resolved_path)
            or resolved_path.startswith((".", "~", "models/"))
            or "\\" in resolved_path
        )
        if is_explicit_local and not os.path.isdir(resolved_path):
            raise RuntimeError(
                f"Model directory not found at '{resolved_path}'. "
                "Set MODEL_PATH to a local model folder or Hugging Face repo ID."
            )

        self.device = torch.device("cuda" if torch.cuda.is_available() else "cpu")

        self.tokenizer = AutoTokenizer.from_pretrained(tokenizer_path)
        self.model = AutoModelForSequenceClassification.from_pretrained(resolved_path)

        self.model.to(self.device)
        self.model.eval()

    # -------------------------
    # MODEL FIRST (PRIMARY)
    # -------------------------
    def predict_type(self, text: str):
        inputs = self.tokenizer(
            text,
            return_tensors="pt",
            truncation=True,
            padding=True,
            max_length=128
        )

        inputs = {k: v.to(self.device) for k, v in inputs.items()}

        with torch.no_grad():
            outputs = self.model(**inputs)

        logits = outputs.logits
        probs = torch.softmax(logits, dim=1)

        confidence, pred = torch.max(probs, dim=1)

        clause_type = type_map[pred.item()]

        return clause_type, confidence.item()

    # -------------------------
    # RULE REFINEMENT (ONLY FIX OBVIOUS CASES)
    # -------------------------
    def refine(self, text, clause_type):
        text = text.lower()

        # VERY STRONG SIGNALS ONLY
        if "penalty" in text or "late fee" in text:
            return "PENALTY"

        if "limitation of liability" in text or "not liable" in text:
            return "LIABILITY"

        if "confidential" in text or "non-disclosure" in text:
            return "CONFIDENTIALITY"

        return clause_type

    # -------------------------
    # FINAL PREDICTION
    # -------------------------
    def predict(self, text: str):
        clause_type, confidence = self.predict_type(text)

        # Apply rules AFTER model
        clause_type = self.refine(text, clause_type)

        risk, explanation = TYPE_TO_RISK.get(
            clause_type,
            ("LOW", "General clause")
        )

        return {
            "label": risk,
            "confidence": round(confidence, 3),
            "type": clause_type,
            "explanation": explanation
        }


# -------------------------
# CONTRACT ANALYZER
# -------------------------
class ContractAnalyzer:
    def __init__(self, model_path=None):
        self.predictor = RiskPredictor(model_path=model_path)

    def analyze(self, contract_text: str):
        contract_text = clean_text(contract_text)
        clauses = extract_clauses(contract_text)

        results = []

        for clause in clauses:
            pred = self.predictor.predict(clause)

            results.append({
                "clause": clause,
                "risk": pred["label"],
                "confidence": pred["confidence"],
                "type": pred["type"],
                "explanation": pred["explanation"]
            })

        return results
