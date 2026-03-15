data analysis prompts
# For data-analyst agent:
"Analyze [DATASET]. Profile: shape, types, nulls, distributions.
Find: top 10 correlations (Pearson + Spearman), outlier clusters,
time-series trends if applicable. Output: structured JSON findings."

# For data-scientist agent:
"Cross-correlate findings from [DATASET_A] and [DATASET_B].
Identify statistically significant relationships (p < 0.05).
Flag any findings that suggest nation-state actor patterns.
Output: correlation matrix, significant pairs, confidence intervals."

# For knowledge-synthesizer:
"Synthesize findings across all datasets. Identify the 5 most
significant patterns. Rank by statistical significance and
potential public impact. Draft 3-sentence executive summary
per finding written for general American audience."