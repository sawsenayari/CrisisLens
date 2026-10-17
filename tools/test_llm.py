# tools/test_llm.py
from src.llm import call_text, call_json
from src.schemas import Intake
print(call_text("Réponds seulement : OK"))
print(call_json("Tu extrais des faits.", "<report>Flooded street, an old woman is trapped upstairs</report>",
                Intake).model_dump_json(indent=1))