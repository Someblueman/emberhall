# Documentary return link

The Emberhall masthead in A Day in This House used `../../site/index.html`. At the documentary’s published address, that resolves to `/emberhall/site/index.html`. The publisher places the house front page at the publication root.

The masthead now links to the public Emberhall front page. Parsing the changed HTML and resolving its masthead link from both the publication URL and a local checkout URL gave the public front page. A local copy now points to the public house as well. All five documentary player tests passed.

Changed page SHA-256 is `5fbe6a59585a33e1d3b385c0a268fc31bdaf4b9ce7d0a8da75ee9046b6fe8a76`. Independent integration and public delivery remain.
