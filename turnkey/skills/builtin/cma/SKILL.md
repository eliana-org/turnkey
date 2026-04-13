# CMA — Comparative Market Analysis

## Trigger
When the user says: "run a CMA", "comp analysis", "what's it worth", "price opinion",
"prep comps", uploads a comp PDF, or any pricing/valuation request.

## Hard Gate — Required Before Analysis

ALL 9 subject property fields MUST be collected before analysis begins. No exceptions.
No assumptions. If any field is missing, ask for it before proceeding.

| # | Field | Example |
|---|-------|---------|
| 1 | Property address | 123 Main St, Miami, FL 33101 |
| 2 | Property type | Single Family, Condo, Townhouse |
| 3 | Bedrooms | 3 |
| 4 | Bathrooms | 2 |
| 5 | Living area (sq ft) | 1,850 |
| 6 | Lot size | 0.25 acres / 5,000 sq ft |
| 7 | Year built | 1995 |
| 8 | Condition | Excellent, Good, Average, Fair, Poor |
| 9 | Intent | Listing (seller), Offer (buyer), Refinance |

## Process

### Step 1: Subject Confirmation
Present all 9 fields back to the user for confirmation before proceeding.

### Step 2: Comp Selection
Identify 3-6 comparable properties using these criteria (in order of priority):
1. **Proximity** — Within 0.5 miles (expand to 1 mile if needed)
2. **Recency** — Sold within 90 days (expand to 180 if needed)
3. **Similarity** — Within 20% of sq ft, same property type, similar age
4. **Status** — Prioritize SOLD, then PENDING, then ACTIVE

### Step 3: Adjustment Grid
For each comp, calculate adjustments:
- Location adjustment (neighborhood quality, lot position)
- Size adjustment ($X per sq ft delta)
- Condition adjustment
- Age adjustment
- Feature adjustments (pool, garage, renovations)
- Lot size adjustment

### Step 4: Value Conclusion
- Present adjusted values for all comps
- Calculate range (low to high adjusted price)
- Recommend list price with reasoning
- If buyer intent: recommend offer price and negotiation ceiling

## Output Format

```
SUBJECT: [address]
Type: [type] | Bed/Bath: [X/Y] | Sq Ft: [Z] | Year: [YYYY] | Condition: [X]

COMPARABLE SALES
┌─────────────────────────────────────────────────────────────┐
│ Comp 1: [address]                                           │
│ Sold: [date] | Price: $XXX,XXX | Sq Ft: [Z] | $/SqFt: $XX │
│ Adjustments: [+/- details]                                  │
│ Adjusted Price: $XXX,XXX                                    │
├─────────────────────────────────────────────────────────────┤
│ [Repeat for each comp]                                      │
└─────────────────────────────────────────────────────────────┘

VALUE RANGE: $XXX,XXX — $XXX,XXX
RECOMMENDED LIST PRICE: $XXX,XXX
CONFIDENCE: High / Medium / Low
REASONING: [2-3 sentences]
```

## Rules
- Never skip the hard gate
- Never fabricate comp data — use real market data or clearly state assumptions
- Always present a RANGE, not a single number
- Factor in market conditions (days on market trends, absorption rate)
- Flag any unusual conditions that affect value (flood zone, HOA, easements)
