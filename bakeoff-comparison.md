# Bake-off comparison

| model | pass | fail | pass rate | cost | tokens in/out | truncated |
| --- | --- | --- | --- | --- | --- | --- |
| glm-5.3-flash | 83 | 2 | 98% | $0.1500 | 824988/52492 | 34 |

## glm-5.3-flash failure kinds

- (2x) evidence quote not verbatim in source
- (1x) unparseable response after retry
