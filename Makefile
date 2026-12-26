.PHONY: bootstrap test test-engine test-studio engine studio

bootstrap:
	./scripts/bootstrap.sh

test: test-engine test-studio

test-engine:
	cd engine && uv run pytest -q

test-studio:
	cd apps/studio && swift test

engine:
	cd engine && uv run sma serve

studio:
	./scripts/bundle-studio.sh && open build/Studio.app
