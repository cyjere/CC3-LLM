# make -> paper.pdf
all: paper.pdf
%.pdf: %.tex
	latexmk -pdf -interaction=nonstopmode $<
clean:
	latexmk -c
