HUGO:=hugo
PYTHON:=python3
LABGEN:=labgen

.PHONY: build clean hugo_build labgen_build

build: hugo_build labgen_build

clean:
	rm -rf public
	rm -rf .lab-build

hugo_build:
	$(HUGO) --minify

labgen_build: hugo_build
	$(PYTHON) -m $(LABGEN)



