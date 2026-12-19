# DECODE - evaluation summary

24 questions x 5 systems. Answer model: `claude-haiku-5-5`, judge: `claude-sonnet-5-5`.

correctness: 0-2 (judge) | coverage: share of key points | hallucination: share of answers with a false fact | numeric_acc: share of expected figures found (numeric questions) | clarity: 1-5 (judge) | flesch: Flesch reading ease (higher = easier) | num_faithful: share of answers whose figures all come from a source (automatic check) | unsupported_numbers: mean count of unsourced figures

```
                                correctness  coverage  hallucination  numeric_acc  num_faithful  unsupported_numbers  clarity  flesch  avg_sentence_len  format_ok  latency_s     tokens
system                                                                                                                                                                                  
LLM only                              1.417     0.688          0.208         0.50         0.417                1.750    4.417  61.817            10.617      0.931      4.790   1176.125
Classic RAG                           1.417     0.750          0.042         0.75         0.792                0.375    4.000  58.236            10.250      0.792      5.420   2545.917
GraphRAG (no tools)                   1.500     0.792          0.083         1.00         0.833                0.167    4.042  56.959             9.514      0.750      5.534   4879.125
DECODE w/o self-check                 1.833     0.944          0.042         1.00         0.667                0.625    4.417  65.648             9.296      0.944      6.613   8617.292
DECODE (graph + tools + check)        1.708     0.889          0.042         1.00         0.958                0.125    4.417  64.988             9.404      0.931      8.290  11436.167
```

## By question type

                          correctness  coverage  numeric_acc  num_faithful
type      system                                                          
concept   decode                1.625     0.875          NaN         0.875
          decode_nocheck        2.000     1.000          NaN         0.750
          graphrag              1.250     0.667          NaN         0.875
          llm_only              1.375     0.708          NaN         0.625
          rag                   1.625     0.875          NaN         0.875
multi_hop decode                1.625     0.792          NaN         1.000
          decode_nocheck        1.625     0.833          NaN         0.875
          graphrag              1.250     0.708          NaN         1.000
          llm_only              1.500     0.792          NaN         0.625
          rag                   1.125     0.625          NaN         1.000
numeric   decode                1.875     1.000         1.00         1.000
          decode_nocheck        1.875     1.000         1.00         0.375
          graphrag              2.000     1.000         1.00         0.625
          llm_only              1.375     0.562         0.50         0.000
          rag                   1.500     0.750         0.75         0.500