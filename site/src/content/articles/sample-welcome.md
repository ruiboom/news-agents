---
story_id: sample-2026-04-24-welcome
headline: The newsroom is live
standfirst: A sample article to verify the publishing pipeline renders correctly end-to-end.
section: technology
published_at: "2026-04-24T12:00:00Z"
format: standard_news
template: standard
homepage_slot: hero_primary
components:
  - hero_image
  - standfirst
  - body
sources:
  - title: Project README
    url: https://example.com/readme
    type: primary
    reliability: high
teaser: Sample article to verify the site renders correctly.
---

This is a sample article written manually to verify that the Astro content collection
is configured correctly and that the article template renders as expected.

When the agents actually run, this article will be replaced by real output. Until
then, it serves as a smoke test for the site.

The homepage should show it in the `hero_primary` slot, and clicking through should
load this page at `/technology/sample-welcome`.
