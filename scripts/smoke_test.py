from src.config import PROVIDER_CHAIN
from src.llm.router import LLMRouter
from src.models import AllProvidersFailedError


def main() -> None:
    router = LLMRouter(PROVIDER_CHAIN)

    for label, prompt, fast in (
        ("Standard", "Rispondi solo con: OK", False),
        ("Veloce", "Cos'è il cifrario Atbash in 1 riga?", True),
    ):
        print(f"\n=== TEST: {label} ===")
        try:
            result = router.ask(prompt, fast_mode=fast)
            print(f"Risposto da: {result.provider_name} ({result.model})")
            print(result.content)
            for attempt in result.skipped:
                print(f"  [saltato] {attempt.provider_name}: {attempt.reason}")
        except AllProvidersFailedError as exc:
            print(exc)


if __name__ == "__main__":
    main()