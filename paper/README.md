# What Does an AI Subscription Buy? Mathematical Principles of Model Selection

Anonymous research manuscript · evidence vintage 17 December 2026.

The main text develops one running purchase decision from a ledger entry
to a dispatch rule, a choice of settings and a renewal schedule. The linked
appendix guide leads to the proofs, algorithms, field measurements, research
dialogue and numerical atlas. Figure 1 is a useful starting point for the
economics. Figures 3–5 explain the geometry. Figure 7 prices a proposed
model by the work it displaces. Figures 10–12 distinguish the three ways to buy.

## Typeset this source distribution

Extract the entire archive into one directory. Its root contains the entry
point, the shared preamble and the precomputed bibliography. All tables,
figures and bibliography databases are included. From that directory:

~~~sh
pdflatex -halt-on-error main.tex
bibtex main
pdflatex -halt-on-error main.tex
pdflatex -halt-on-error main.tex
~~~

If a local TeX distribution changes pagination, repeat the last pass until
page references settle. Alternatively run `latexmk -pdf main.tex`. A clean
build uses TeX Live 2026, `acmart` 2.16 in two-column SIGCONF mode and
`ACM-Reference-Format`. The anonymous manuscript uses `nonacm` for circulation
without a publisher's copyright block, venue assignment or publication DOI.
The viewable contents are self-contained; external links identify cited works.
Typesetting requires neither a Python environment nor model access.

## Numerical supplements

These two archives serve distinct uses and can be opened independently of
this source distribution.

* **Evidence Companion** (`evidence.zip`): extract, then open `index.html`.
  Inspect every input, numerical table, unit and source; follow an example
  into the raw records, or evaluate a menu independently in the browser.
* **Reproduction Kit** (`replication.zip`): extract separately. The enclosed
  README gives the commands to regenerate the analyses, all seventeen vector
  figures and the numerical table fragments from the frozen observations.
  Its optional Lean check proves the polygon identities in Appendix B.

The source distribution reproduces the manuscript layout. The kit reproduces
the quantities and the graphics that the manuscript displays.
