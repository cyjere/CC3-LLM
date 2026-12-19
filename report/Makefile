# make        -> paper.pdf + requirements.pdf
all: paper.pdf requirements.pdf
%.pdf: %.tex
	latexmk -pdf -interaction=nonstopmode $<
clean:
	latexmk -c
