# NeuroStroke AI — BHSD Hybrid CNN + ViT Ablation & Research Report

| Model Architecture | Accuracy | Macro F1 | Macro AUROC | ECE (after T*) | Grad-CAM Pointing | Energy-in-Mask | Mean JS Disagreement |
|---|---:|---:|---:|---:|---:|---:|---:|
| `cnn_only` | 0.5050 | 0.4760 | 0.7585 | 0.1295 | 0.0495 | 0.0205 | 0.0000 |
| `vit_only` | 0.4950 | 0.4727 | 0.7388 | 0.0454 | 0.0198 | 0.0107 | 0.0000 |
| `hybrid_concat` | 0.4703 | 0.4225 | 0.7526 | 0.1033 | 0.0050 | 0.0085 | 0.2495 |
| `hybrid_moe_guided` | 0.5446 | 0.4568 | 0.7880 | 0.1099 | 0.0347 | 0.0099 | 0.1996 |

## Paired Statistical Significance Tests

```json
{
  "hybrid_moe_guided_vs_cnn_only": {
    "mcnemar_accuracy": {
      "n_samples": 202,
      "a_only_correct": 23,
      "b_only_correct": 31,
      "discordant_pairs": 54,
      "p_value": 0.340891,
      "significant_p05": false
    },
    "wilcoxon_gradcam_energy": {
      "n_pairs": 202,
      "mean_diff_b_minus_a": -0.01063,
      "statistic": 6864.5,
      "p_value": 6.9e-05,
      "significant_p05": true
    }
  },
  "hybrid_moe_guided_vs_vit_only": {
    "mcnemar_accuracy": {
      "n_samples": 202,
      "a_only_correct": 20,
      "b_only_correct": 30,
      "discordant_pairs": 50,
      "p_value": 0.202639,
      "significant_p05": false
    },
    "wilcoxon_gradcam_energy": {
      "n_pairs": 202,
      "mean_diff_b_minus_a": -0.00077,
      "statistic": 8917.0,
      "p_value": 0.135204,
      "significant_p05": false
    }
  },
  "hybrid_moe_guided_vs_hybrid_concat": {
    "mcnemar_accuracy": {
      "n_samples": 202,
      "a_only_correct": 12,
      "b_only_correct": 27,
      "discordant_pairs": 39,
      "p_value": 0.023703,
      "significant_p05": true
    },
    "wilcoxon_gradcam_energy": {
      "n_pairs": 202,
      "mean_diff_b_minus_a": 0.00143,
      "statistic": 9096.0,
      "p_value": 0.201565,
      "significant_p05": false
    }
  }
}
```
