# Import and prove a midgame

Import `7663722372177157133642212515`. The board opens at ply 28. Run **Analyze position** and confirm the optimal move in column 6. Ruby can force a win in 13 plies. Open the proof and select **Lower bound**. Follow column 6 to see all covered Amber replies. Select **Upper bound** to inspect the evidence against a quicker win.

Reproduce the move vector and certificate independently:

```sh
make query MOVES=7663722372177157133642212515
make prove MOVES=7663722372177157133642212515
make verify-proof PROOF=build/proof.json
```

The sample includes multiple credible-looking losing columns. The native move vector and independent certificate share a fixture witness. [Fixture](../../data/demo.json) · [Certificate](../../web/proof.json) · [Scalar verifier](../../tools/proof.py)
