import { defineCollection, z } from 'astro:content';

const articles = defineCollection({
  type: 'content',
  schema: z.object({
    story_id: z.string(),
    headline: z.string(),
    standfirst: z.string(),
    section: z.string(),
    published_at: z.string(),
    updated_at: z.string().optional(),
    format: z.enum(['standard_news', 'news_brief', 'explainer', 'roundup', 'live_update']),
    template: z.enum(['standard', 'standard_with_sidebar', 'longform', 'brief_card', 'live']),
    hero_image: z.object({
      src: z.string().optional(),
      alt: z.string(),
      caption: z.string(),
      credit: z.string().optional(),
      rights: z.string(),
    }).optional(),
    homepage_slot: z.enum([
      'hero_primary', 'hero_secondary', 'lead_section', 'standard_card', 'ticker', 'none'
    ]).default('none'),
    components: z.array(z.string()).default(['standfirst', 'body']),
    sources: z.array(z.object({
      title: z.string(),
      url: z.string().url(),
      type: z.string(),
      reliability: z.string(),
    })).default([]),
    teaser: z.string().optional(),
    unverified: z.array(z.string()).optional(),
    qa_notes: z.array(z.object({
      severity: z.enum(['low', 'medium', 'high']),
      message: z.string(),
    })).optional(),
  }),
});

export const collections = { articles };
