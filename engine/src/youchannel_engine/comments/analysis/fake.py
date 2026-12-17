"""LLM de teste do modo `fake_pipeline`: classifica tudo como "outro" e não acha temas."""

from __future__ import annotations

import json
import re


class LLMFalsoDeComentarios:
    def complete(self, system: str, user: str) -> str:
        if "classifica" in system:
            total = len(re.findall(r"^\d+\. ", user, flags=re.MULTILINE))
            return json.dumps(
                {"classificacoes": [{"n": n, "categoria": "outro"} for n in range(1, total + 1)]}
            )
        return json.dumps({"temas": []})
