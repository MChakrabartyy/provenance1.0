# One container

Layer: Decisions

**Context.** The product is a website, an API and an MCP server, run by one person at no cost.

**Choice.** One [container](../container.md) serves all three from one address.

**Rejected.** Hosting the site and the API apart. That adds cross-site rules, two deploys and versions that can disagree.

**Cost.** They scale together, and a restart takes all three down for a moment.
