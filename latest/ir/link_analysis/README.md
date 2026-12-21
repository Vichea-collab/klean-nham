# Food article link analysis

The graph contains 30 English Wikipedia articles and 112 directed links. Each edge records a hyperlink from an article's prose or lists to another article in the selected corpus. The collection filters out navigation boxes, infoboxes, references, duplicate links, and self-links. The frozen corpus stores article revision URLs and counts of words from the title and introductory paragraphs. [MediaWiki Action API](https://www.mediawiki.org/wiki/API:Parsing_wikitext) · [Wikimedia attribution and licensing](https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use#7._Licensing_of_Content)

Each numbered circle in the diagram represents one article. The arrow from node 1 (Cambodian cuisine) to node 8 (Fish amok) marks an actual hyperlink. [Directed graph and article key](directed_graph.png)

PageRank used a damping factor of 0.85. Cambodian cuisine ranked highest at 0.124. Fifteen articles link to it, including Fish sauce, Thai cuisine, Shrimp paste, and Prahok, which also rank highly in this graph. PageRank divides each source's contribution across its outgoing links. [Page scores](nodes.csv) · [Directed edges](edges.csv)

For HITS, the five highest BM25 matches seed each query's base set, which includes their incoming and outgoing neighbors. For “Khmer steamed fish curry,” Samlor machu ktis scores highest as a hub, and Cambodian cuisine scores highest as an authority. Fish amok remains the top search result with both link-based variants. [Query-specific hub and authority scores](hits.csv) · [Ranked results](rankings.csv)

## Retrieval comparison

| Method | Mean nDCG@5 |
|---|---:|
| BM25 | 0.743 |
| BM25 + PageRank | 0.729 |
| BM25 + HITS authority | 0.717 |

All methods ranked the same lexical candidates for each of 14 queries. Each link variant used 80% normalized BM25 and 20% normalized link score. The curated judgments use relevance 2 for direct answers, 1 for supporting pages, and 0 for unlisted articles. [Summary](summary.csv) · [Per-query metrics](per_query.csv) · [Figure](link_analysis.png)

PageRank lifted “fermented seafood condiments” from 0.390 to 0.637 by moving Shrimp paste and Prahok higher and bringing Fish sauce into the top five. For “aromatic paste for Cambodian curries,” both link variants pushed Kroeung out of the top five and reduced nDCG@5 from 0.281 to zero. Each link variant improved two queries, reduced three, and tied BM25 on nine.

This is a small English-language experiment on article retrieval. The topic judgments were curated for the experiment and have no independent review. On this sample, BM25 had the highest mean nDCG@5 at the tested weights.
