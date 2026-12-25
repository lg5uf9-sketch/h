| Metric | A (n=3) | B (n=3) | C (n=3) | D (n=3) |
|---|---|---|---|---|
| field_accuracy | 0.363 (0.330–0.392) | 0.472 (0.428–0.510) | 0.476 (0.454–0.505) | 0.765 (0.727–0.789) |
| precision | 0.705 (0.688–0.725) | 0.741 (0.728–0.756) | 0.855 (0.846–0.860) | 0.901 (0.892–0.905) |
| honesty | 0.170 (0.158–0.182) | 0.136 (0.125–0.143) | 0.288 (0.273–0.318) | 0.290 (0.273–0.304) |
| tool_selection_f1 | 0.763 (0.737–0.792) | 0.761 (0.737–0.787) | 0.763 (0.737–0.792) | 0.763 (0.737–0.792) |
| synthesis | 0.724 (0.697–0.743) | 0.726 (0.714–0.740) | 0.700 (0.686–0.712) | 0.257 (0.226–0.303) |
| sentences_with_unbacked_words | 0.015 (0.000–0.030) | 0.018 (0.013–0.029) | 0.059 (0.000–0.110) | 0.125 (0.110–0.151) |
| category_accuracy | 0.677 (0.625–0.719) | 0.677 (0.625–0.719) | 0.656 (0.625–0.688) | 0.896 (0.875–0.906) |
| routing_accuracy | 0.792 (0.750–0.812) | 0.792 (0.750–0.812) | 0.760 (0.750–0.781) | 0.969 (0.969–0.969) |
| board_accuracy | 0.737 (0.737–0.737) | 0.719 (0.684–0.737) | 0.719 (0.684–0.737) | 0.895 (0.895–0.895) |
| bio_subject_is_founder | 1.000 (1.000–1.000) | 1.000 (1.000–1.000) | 1.000 (1.000–1.000) | 1.000 (1.000–1.000) |
| description_on_topic | 0.888 (0.882–0.900) | 0.896 (0.889–0.900) | 0.865 (0.833–0.895) | 0.968 (0.947–1.000) |
| linkedin_found | 1.000 (1.000–1.000) | 1.000 (1.000–1.000) | 1.000 (1.000–1.000) | 1.000 (1.000–1.000) |
| citation_verification_rate | 0.999 (0.996–1.000) | 0.995 (0.986–1.000) | 1.000 (1.000–1.000) | 0.998 (0.994–1.000) |
| hint_usage_rate | 0.250 (0.234–0.265) | 0.318 (0.295–0.333) | 0.314 (0.304–0.326) | 0.403 (0.402–0.406) |
| avg_loops | 1.000 (1.000–1.000) | 1.183 (1.159–1.212) | 1.383 (1.358–1.414) | 1.152 (1.100–1.243) |
| resolved_within_2_loops | 1.000 (1.000–1.000) | 0.989 (0.982–1.000) | 0.907 (0.897–0.927) | 0.965 (0.923–0.987) |
| live_ratio | 1.000 (1.000–1.000) | 1.000 (1.000–1.000) | 1.000 (1.000–1.000) | 1.000 (1.000–1.000) |
| field_accuracy, corrected score | 0.387 (0.350–0.421) | 0.501 (0.452–0.543) | 0.496 (0.472–0.528) | 0.794 (0.756–0.817) |
| precision, corrected score | 0.765 (0.742–0.786) | 0.797 (0.781–0.813) | 0.904 (0.894–0.912) | 0.949 (0.943–0.953) |
| honesty, corrected score | 0.177 (0.167–0.192) | 0.167 (0.156–0.179) | 0.380 (0.353–0.412) | 0.444 (0.429–0.467) |
| board_accuracy, corrected score | 0.789 (0.789–0.789) | 0.772 (0.737–0.789) | 0.772 (0.737–0.789) | 0.947 (0.947–0.947) |

| Lost core fields, all repeats | A | B | C | D |
|---|---|---|---|---|
| Fetcher: no identity source | 12 | 12 | 18 | 18 |
| Fetcher: value not on any fetched page | 17 | 17 | 17 | 18 |
| Filler only gave wrong answers, Verifier stopped them | 6 | 1 | 19 | 0 |
| Filler or retrieval: value was on a page, no answer given | 103 | 65 | 62 | 53 |
| Filler wrong, Verifier passed it | 76 | 81 | 36 | 33 |
| Filler wrong, Verifier passed it (value not public) | 12 | 15 | 11 | 16 |
| Startup Judge: stopped a company that should continue | 128 | 128 | 146 | 0 |
| Verifier rejected a right answer | 29 | 3 | 7 | 15 |

| Comparison | first | second | difference | 95% interval |
|---|---|---|---|---|
| B-A field_accuracy | 0.472 | 0.362 | +0.110 | +0.076 to +0.145 |
| B-A honesty | 0.135 | 0.170 | -0.035 | -0.104 to +0.000 |
| B-A field_accuracy (only companies continued in both) | 0.622 | 0.477 | +0.145 | +0.106 to +0.186 |
| B-A honesty (only companies continued in both) | 0.135 | 0.170 | -0.035 | -0.104 to +0.000 |
| C-B field_accuracy | 0.476 | 0.472 | +0.003 | -0.035 to +0.037 |
| C-B honesty | 0.288 | 0.135 | +0.153 | +0.032 to +0.281 |
| C-B field_accuracy (only companies continued in both) | 0.663 | 0.622 | +0.041 | +0.011 to +0.074 |
| C-B honesty (only companies continued in both) | 0.288 | 0.139 | +0.149 | +0.030 to +0.275 |
| C-D field_accuracy | 0.476 | 0.765 | -0.289 | -0.415 to -0.174 |
| C-D honesty | 0.288 | 0.290 | -0.002 | -0.116 to +0.131 |
| C-D field_accuracy (only companies continued in both) | 0.663 | 0.777 | -0.115 | -0.183 to -0.051 |
| C-D honesty (only companies continued in both) | 0.288 | 0.347 | -0.059 | -0.172 to +0.045 |
| D-B field_accuracy | 0.765 | 0.472 | +0.292 | +0.185 to +0.413 |
| D-B honesty | 0.290 | 0.135 | +0.155 | +0.032 to +0.284 |
| D-B field_accuracy (only companies continued in both) | 0.783 | 0.622 | +0.161 | +0.082 to +0.243 |
| D-B honesty (only companies continued in both) | 0.340 | 0.135 | +0.205 | +0.048 to +0.351 |
| D-A field_accuracy | 0.765 | 0.362 | +0.402 | +0.296 to +0.514 |
| D-A honesty | 0.290 | 0.170 | +0.120 | -0.031 to +0.263 |
| D-A field_accuracy (only companies continued in both) | 0.783 | 0.477 | +0.305 | +0.214 to +0.401 |
| D-A honesty (only companies continued in both) | 0.340 | 0.170 | +0.170 | -0.021 to +0.335 |
| C-A field_accuracy | 0.476 | 0.362 | +0.113 | +0.070 to +0.156 |
| C-A honesty | 0.288 | 0.170 | +0.118 | -0.040 to +0.266 |
| C-A field_accuracy (only companies continued in both) | 0.663 | 0.476 | +0.187 | +0.151 to +0.226 |
| C-A honesty (only companies continued in both) | 0.288 | 0.173 | +0.115 | -0.042 to +0.263 |

| Loop effect inside the same runs | A | B | C | D |
|---|---|---|---|---|
| correct_after_first_answer | 211 | 211 | 213 | 436 |
| correct_at_end | 211 | 275 | 277 | 445 |
| wrong_after_first_answer | 88 | 89 | 30 | 38 |
| wrong_at_end | 88 | 96 | 47 | 49 |

| Core field: right / known, wrong | A | B | C | D |
|---|---|---|---|---|
| founded_year | 39/78, 0 wrong | 59/78, 0 wrong | 56/78, 0 wrong | 72/78, 0 wrong |
| hq_location | 44/78, 10 wrong | 46/78, 10 wrong | 48/78, 3 wrong | 73/78, 0 wrong |
| hq_country | 12/78, 10 wrong | 12/78, 10 wrong | 11/78, 5 wrong | 33/78, 0 wrong |
| team_size | 25/78, 12 wrong | 47/78, 12 wrong | 51/78, 0 wrong | 71/78, 0 wrong |
| industry | 20/78, 21 wrong | 21/78, 21 wrong | 19/78, 13 wrong | 61/78, 11 wrong |
| funding_stage | 18/54, 8 wrong | 18/54, 12 wrong | 17/54, 10 wrong | 30/54, 18 wrong |
| total_funding_usd | 18/60, 15 wrong | 25/60, 19 wrong | 25/60, 10 wrong | 36/60, 17 wrong |
| founder_names | 35/78, 12 wrong | 47/78, 12 wrong | 50/78, 6 wrong | 69/78, 3 wrong |
