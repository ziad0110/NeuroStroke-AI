# NeuroStroke AI — BHSD Hybrid CNN + ViT Ablation & Research Report

| Model Architecture | Accuracy | Macro F1 | Macro AUROC | ECE (after T*) | Grad-CAM Pointing | Energy-in-Mask | Mean JS Disagreement |
|---|---:|---:|---:|---:|---:|---:|---:|
| `cnn_only` | 0.4059 | 0.3929 | 0.6682 | 0.0555 | 0.0099 | 0.0075 | 0.0000 |
| `vit_only` | 0.4109 | 0.3865 | 0.7381 | 0.0764 | 0.0099 | 0.0062 | 0.0000 |
| `hybrid_concat` | 0.4604 | 0.4531 | 0.7462 | 0.0499 | 0.0149 | 0.0071 | 0.2042 |
| `hybrid_moe_guided` | 0.4653 | 0.4520 | 0.7585 | 0.0567 | 0.0149 | 0.0071 | 0.1918 |

## Paired Statistical Significance Tests

```json
{
  "hybrid_moe_guided_vs_cnn_only": {
    "mcnemar_accuracy": {
      "n_samples": 202,
      "a_only_correct": 23,
      "b_only_correct": 35,
      "discordant_pairs": 58,
      "p_value": 0.148006,
      "significant_p05": false
    },
    "wilcoxon_gradcam_energy": {
      "n_pairs": 202,
      "mean_diff_b_minus_a": -0.00038,
      "statistic": 9320.0,
      "p_value": 0.262802,
      "significant_p05": false
    }
  },
  "hybrid_moe_guided_vs_vit_only": {
    "mcnemar_accuracy": {
      "n_samples": 202,
      "a_only_correct": 21,
      "b_only_correct": 32,
      "discordant_pairs": 53,
      "p_value": 0.168978,
      "significant_p05": false
    },
    "wilcoxon_gradcam_energy": {
      "n_pairs": 202,
      "mean_diff_b_minus_a": 0.0009,
      "statistic": 9077.5,
      "p_value": 0.193769,
      "significant_p05": false
    }
  },
  "hybrid_moe_guided_vs_hybrid_concat": {
    "mcnemar_accuracy": {
      "n_samples": 202,
      "a_only_correct": 20,
      "b_only_correct": 21,
      "discordant_pairs": 41,
      "p_value": 1.0,
      "significant_p05": false
    },
    "wilcoxon_gradcam_energy": {
      "n_pairs": 202,
      "mean_diff_b_minus_a": 8e-05,
      "statistic": 9390.0,
      "p_value": 0.357029,
      "significant_p05": false
    }
  }
}
```
