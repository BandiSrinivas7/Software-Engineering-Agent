.PHONY: install test demo eval lint
install:
	pip install -e ".[anthropic,dev]"
test:
	pytest
demo:
	sweagent demo
eval:
	sweagent eval --llm anthropic --out eval-results
lint:
	ruff check src tests
