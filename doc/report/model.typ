// =====================================================================
// Global Setup
// =====================================================================
#let global_styles(body) = {
  show link: set text(fill: rgb("#1a73e8"))  
  
  show heading: set block(above: 1.4em, below: 0.8em)

  set bibliography(title: [Bibliographie], full: true)

  body
}

// =====================================================================
// Cover page
// =====================================================================
#let cover_page(title:[], team:[], authors:[], tutor: [], project: [], logo_path: "img/ensai_logo.png") = {
  align(horizon + center)[
    #image(logo_path, width: 65%)
    #v(3em)
    #line(start: (0cm, 0cm), end: (17cm, 0%), stroke: (thickness: 2pt))
    #text(size: 24pt, weight: "bold", title)\
    #line(start: (0cm, 0cm), end: (17cm, 0%), stroke: (thickness: 2pt))
    #v(1em)
    #text(size: 14pt, team)\
    #v(0.4em)
    #text(size: 12pt, style: "italic")[Rapport final]
    #v(1.6em)
  ]

  grid(
    columns: (1fr, 1fr),
    align: (left, right),
    [
      *Étudiants :* \
      #authors.map(a => [#a]).join("\n")
    ],
    [
      *Encadrant :* \
      #tutor
    ]
  )

  align(bottom + center)[
    #v(5em)
    #text(project)
  ]
}

// =====================================================================
// Template
// =====================================================================
#let project_template(
  title: [], team: [], authors: [], tutor: [], project: [], 
  logo_path: "img/ensai_logo.png",
  body 
) = {
  show: global_styles

  set page(footer: none)

  cover_page(
    title: title, team: team, authors: authors, 
    tutor: tutor, project: project, logo_path: logo_path
  )

  // Table of contents
  pagebreak()
  set page(fill: none, margin: (x: 1.5cm, top: 2.0cm, bottom: 2.0cm))
  {
    show outline.entry.where(level: 1): it => {
      v(0.6em, weak: true)
      strong(it)
    }
    show outline.entry.where(level: 2): it => {
      v(0.12em, weak: true)
      it
    }
    set text(size: 8.5pt)
    set par(leading: 0.35em)
    outline(indent: 1.2em, depth: 2, title: [Table des matières])
    v(1.2em)
    outline(title: [Table des figures], target: figure.where(kind: "quarto-float-fig"))
  }

  // Page numbering begins after the table of contents
  pagebreak()
  counter(page).update(1)
  set page(footer: context { set align(center); counter(page).display() })

  body
}