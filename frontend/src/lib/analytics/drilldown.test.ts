import { describe, expect, it } from "vitest";
import {
  wilayaDrill,
  emojiDrill, hashtagDrill, heatDrill, sourceDrill, topicDrill, wordDrill,
  detractorDrill, negativeDrill, velocityDrill,
  channelSentimentDrill, entityDrill, entitySentimentDrill, entityTimeDrill, entityTopicDrill, drillQuery, emotionDrill, growthDrill, intentDrill, isEmpty, sankeyDrill, sentimentDrill,
  timelineDrill, timelineSentimentDrill, withoutKey,
} from "./drilldown";

describe("drill-down contract", () => {
  it("timeline buckets open their local day (and hour)", () => {
    const b = { t: "2026-12-08T14:00:00+01:00", volume: 3, engagement: 0 };
    expect(timelineDrill(b, "day")).toEqual({ day: "2026-12-08" });
    expect(timelineDrill(b, "hour")).toEqual({ day: "2026-12-08", hour: 14 });
  });

  it("donut and waterfall", () => {
    expect(sentimentDrill("negative")).toEqual({ sentiment: "negative" });
    expect(growthDrill({ key: "tiktok", base: 3, value: 2, delta: -2 })).toEqual({ channel: "tiktok" });
    expect(growthDrill({ key: "previous", base: 0, value: 9, delta: 0 })).toBeNull();
    expect(growthDrill({ key: "current", base: 0, value: 9, delta: 0 })).toBeNull();
  });

  it("serialises as d_* parameters and removes chips", () => {
    const d = { channel: "facebook", day: "2026-12-08", hour: 0 };
    expect(drillQuery(d).toString()).toBe("d_channel=facebook&d_day=2026-12-08&d_hour=0");
    expect(withoutKey(d, "hour")).toEqual({ channel: "facebook", day: "2026-12-08" });
    expect(isEmpty({})).toBe(true);
    expect(isEmpty(withoutKey({ channel: "web" }, "channel"))).toBe(true);
  });
});

describe("drill-down contract, tab 2", () => {
  it("sentiment charts", () => {
    expect(channelSentimentDrill("tiktok", "negative")).toEqual({ channel: "tiktok", sentiment: "negative" });
    expect(timelineSentimentDrill({ t: "2026-12-08T00:00:00+01:00" }, "day", "positive"))
      .toEqual({ day: "2026-12-08", sentiment: "positive" });
    expect(emotionDrill("joy")).toEqual({ emotion: "joy" });
    expect(intentDrill("boycott_intent")).toEqual({ intent: "boycott_intent" });
  });

  it("sankey nodes and links (topics may contain ':' or spaces)", () => {
    expect(sankeyDrill({ id: "channel:facebook" })).toEqual({ channel: "facebook" });
    expect(sankeyDrill({ id: "topic:service client" })).toEqual({ topic: "service client" });
    expect(sankeyDrill({ source: "topic:prix: hausse", target: "sentiment:negative" }))
      .toEqual({ topic: "prix: hausse", sentiment: "negative" });
    expect(sankeyDrill({ source: "channel:web", target: "topic:prix" })).toEqual({ channel: "web", topic: "prix" });
    expect(sankeyDrill({ id: "nothing" })).toBeNull();
  });
});

describe("drill-down contract, tab 3", () => {
  it("competition charts count the brand and its competitors", () => {
    const q = drillQuery(entityDrill("Ooredoo"));
    expect(q.get("d_entity")).toBe("Ooredoo");
    expect(q.getAll("entity_type")).toEqual(["brand", "competitor"]);
    expect(entityTimeDrill("Djezzy", { t: "2026-12-08T09:00:00+01:00" }, "hour"))
      .toEqual({ day: "2026-12-08", hour: 9, entity: "Djezzy", entity_types: ["brand", "competitor"] });
    expect(entitySentimentDrill("Mobilis", "negative").sentiment).toBe("negative");
    expect(entityTopicDrill("Mobilis", "prix").topic).toBe("prix");
    expect(isEmpty(withoutKey(entityDrill("x"), "entity"))).toBe(true);
  });
});

describe("drill-down contract, tab 4", () => {
  it("crisis charts", () => {
    expect(velocityDrill({ t: "2026-12-09T23:00:00+01:00" })).toEqual({ day: "2026-12-09", hour: 23 });
    expect(detractorDrill("name:Ali")).toEqual({ source: "name:Ali", sentiment: "negative" });
    expect(negativeDrill()).toEqual({ sentiment: "negative" });
  });
});

describe("drill-down contract, tab 5", () => {
  it("audience charts", () => {
    expect(topicDrill("prix")).toEqual({ topic: "prix" });
    expect(wordDrill("panne")).toEqual({ word: "panne" });
    expect(hashtagDrill("djezzy")).toEqual({ hashtag: "djezzy" });
    expect(emojiDrill("😡")).toEqual({ emoji: "😡" });
    expect(drillQuery(heatDrill(1, 0)).toString()).toBe("d_hour=0&d_weekday=1");
    expect(sourceDrill("name:Ali")).toEqual({ source: "name:Ali" });
  });
});

describe("drill-down contract, P9", () => {
  it("wilayas", () => {
    expect(drillQuery(wilayaDrill("31")).toString()).toBe("d_wilaya=31");
  });
});
