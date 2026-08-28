# Diagramme d'activité

> Un diagramme UML d'activité modélise le flux de travail d'un processus : la séquence des activités et
> des décisions dans un système. Il illustre comment les actions s'enchaînent et comment les choix
> sont faits.

Ce diagramme est codé avec [mermaid](https://mermaid.js.org/syntax/stateDiagram.html).

Pour l'afficher dans VSCode : extension **Markdown Preview Mermaid Support**, puis **CTRL + K**, **V**.

```mermaid
stateDiagram
    [*] --> Accueil
    Accueil --> [*]
```
