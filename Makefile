IMAGE = blender-arrange-addon
DOCKER_RUN = docker run --rm -v $(PWD):/app -w /app

PARAMS = examples/bar_default.json
OUT = out/render.png

.PHONY: docker-build format lint test bpy-one bpy-test render smoke ci zip ui-shot

docker-build:
	docker build -t $(IMAGE) .

format:
	$(DOCKER_RUN) --entrypoint ruff $(IMAGE) format arrange_addon tests scripts

lint:
	$(DOCKER_RUN) --entrypoint ruff $(IMAGE) format --check arrange_addon tests scripts
	$(DOCKER_RUN) --entrypoint ruff $(IMAGE) check arrange_addon tests scripts

test:
	$(DOCKER_RUN) --entrypoint python3 $(IMAGE) -m pytest -q

bpy-one:
	$(DOCKER_RUN) --entrypoint blender $(IMAGE) --background --factory-startup \
	  --python-exit-code 1 --python $(FILE)

bpy-test:
	$(DOCKER_RUN) --entrypoint bash $(IMAGE) -c \
	  'for f in tests/bpy/test_*.py; do \
	     blender --background --factory-startup --python-exit-code 1 --python $$f || exit 1; \
	   done'

render:
	$(DOCKER_RUN) --entrypoint blender $(IMAGE) --background --factory-startup \
	  --python-exit-code 1 --python arrange_addon/headless/run.py -- \
	  --params $(PARAMS) --render $(OUT)

smoke:
	$(MAKE) render PARAMS=examples/ci_smoke.json OUT=out/ci_smoke.png
	$(MAKE) render PARAMS=examples/library_smoke.json OUT=out/library_smoke.png

ci: docker-build lint test bpy-test smoke

zip:
	mkdir -p dist && zip -r dist/arrange_addon.zip arrange_addon -x "*/__pycache__/*"

# Host Blender + xvfb (not Docker). env -u strips Wayland so the window
# opens on the virtual display, never on the user's desktop.
ui-shot:
	env -u WAYLAND_DISPLAY -u WAYLAND_SOCKET \
	  xvfb-run -a -s "-screen 0 2560x1440x24" \
	  blender --factory-startup --window-geometry 0 0 2560 1440 \
	  --python scripts/ui_screenshot.py
