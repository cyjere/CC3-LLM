# DECODE - evaluation summary

54 questions x 5 systems. Answer model: `claude-haiku-5-5`, judge: `claude-sonnet-5-5`.

correctness: 0-2 (judge) | coverage: share of key points | hallucination: share of answers with a false fact | numeric_acc: share of expected figures found (numeric questions) | clarity: 1-5 (judge) | flesch: Flesch reading ease (higher = easier) | num_faithful: share of answers whose figures all come from a source (automatic check) | unsupported_numbers: mean count of unsourced figures

```
                                correctness  coverage  hallucination  numeric_acc  num_faithful  unsupported_numbers  clarity  flesch  avg_sentence_len  format_ok  latency_s     tokens
system                                                                                                                                                                                  
LLM only                              1.278     0.614          0.093        0.312         0.815                0.741    4.111  62.004            10.812      0.796      5.485   1295.037
Classic RAG                           0.981     0.515          0.056        0.375         0.852                0.222    3.426  55.160            11.125      0.722      5.797   2938.611
GraphRAG (no tools)                   0.907     0.423          0.000        0.875         0.852                0.167    2.778  58.876            11.503      0.500      6.136   7041.778
DECODE w/o self-check                 1.519     0.765          0.037        1.000         0.870                0.259    3.667  63.906            10.504      0.772      7.715  13976.722
DECODE (graph + tools + check)        1.444     0.688          0.019        1.000         1.000                0.000    3.574  62.962            10.436      0.753      8.233  15602.111
```

## By question type

                          correctness  coverage  numeric_acc  num_faithful
type      system                                                          
concept   decode                1.375     0.708          NaN         1.000
          decode_nocheck        1.750     0.875          NaN         0.750
          graphrag              1.000     0.521          NaN         0.875
          llm_only              1.500     0.792          NaN         0.750
          rag                   1.125     0.604          NaN         1.000
multi_hop decode                1.500     0.750          NaN         1.000
          decode_nocheck        1.500     0.792          NaN         0.875
          graphrag              0.750     0.375          NaN         1.000
          llm_only              1.375     0.792          NaN         0.875
          rag                   1.250     0.625          NaN         0.875
numeric   decode                2.000     1.000        1.000         1.000
          decode_nocheck        1.875     1.000        1.000         0.500
          graphrag              1.750     0.875        0.875         0.500
          llm_only              1.250     0.438        0.312         0.125
          rag                   0.875     0.438        0.375         0.250
textbook  decode                1.300     0.583          NaN         1.000
          decode_nocheck        1.367     0.667          NaN         1.000
          graphrag              0.700     0.289          NaN         0.900
          llm_only              1.200     0.567          NaN         1.000
          rag                   0.900     0.483          NaN         0.967