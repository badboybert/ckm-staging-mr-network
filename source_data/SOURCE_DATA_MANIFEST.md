# Source data manifest

Every source-data file shipped with the manuscript as Additional file 4, with the display
item it backs. The map is derived from the files each figure is drawn from, so it cannot fall
out of step with the figures.

| Display item | Source-data file(s) |
|---|---|
| Figure 1 | `fig1_bootstrap.csv`, `fig1_cac_staging.csv`, `fig1_constrained_nulls.csv`, `fig1_edges.csv`, `fig1_null_robustness.csv`, `fig1_permnull.csv`, `fig1_staging_stat.csv`, `forward_local_edges.csv`, `staging_ledger_native.csv` |
| Figure 1 (panel data preparation) | `fig1_edges.csv`, `fig1_permnull.csv`, `fig1_poscontrols.csv`, `fig1_staging_stat.csv` |
| Figure 2 | `fig2_mediation.csv`, `hf_subtype_heterogeneity.csv`, `mediation_covariance_sensitivity.csv`, `mvmr_cascade.csv`, `mvmr_robust.csv`, `network_hfsubtypes_allcause.csv` |
| Figure 3 | `cause_headline.csv`, `cause_negcontrol_pairs.csv`, `fig3_h5_estimators.csv`, `forward_local_edges.csv`, `mrpresso_headline.csv`, `mvmr_apob.csv`, `mvmr_lipid_fulldensity.csv`, `suppfig3_scatter.csv`, `suppfig3_slopes.csv` |
| Figure 4 | `eur_vs_eas_comparison.csv`, `fig1_permnull.csv`, `fig1_staging_stat.csv`, `fig4_portability.csv`, `fig4_portability_meta.csv`, `fig5_source.csv`, `interaction_global_scale.csv`, `network_crosscohort_bbj_tpmi.csv`, `suppfig6_null_BBJ.csv`, `suppfig6_null_TPMI.csv`, `suppfig6_observed.csv`, `tpmi_bbj_eur_comparison.csv` |
| Figure 4; Supplementary Figure S6 (panel data preparation) | `eur_vs_eas_comparison.csv`, `fig5_source.csv`, `koges_dm_bmi_persnp_wald.csv`, `koges_triangulation.csv`, `network_eas_edges.csv`, `network_eas_meta_fixed.csv`, `network_eas_meta_random.csv`, `network_tpmi_full.csv`, `renal_contrast.csv` |
| Figure 4b (staging permutation nulls) | `forward_local_edges.csv`, `network_eas_edges.csv`, `network_tpmi_full.csv`, `suppfig6_observed.csv` |
| Figures 1, 2, 3 and 4; Supplementary Figure S7 (panel data preparation) | `fig1_bootstrap.csv`, `fig1_cac_staging.csv`, `fig1_constrained_nulls.csv`, `fig1_loo.csv`, `fig1_null_robustness.csv`, `fig2_mediation.csv`, `fig3_h5_estimators.csv`, `fig4_portability.csv`, `fig4_portability_meta.csv`, `fig5_interaction.csv`, `interaction_global_scale.csv`, `mediation_covariance_sensitivity.csv`, `renal_contrast.csv` |
| Supplementary Figure S1 | `forward_local_edges.csv` |
| Supplementary Figure S2 | `forward_local_edges.csv` |
| Supplementary Figure S3 | `forward_local_edges.csv`, `suppfig3_scatter.csv`, `suppfig3_slopes.csv` |
| Supplementary Figure S4 | `forward_local_edges.csv`, `leaveoneout_headline.csv` |
| Supplementary Figure S5 | `forward_local_edges.csv`, `sensitivity_noukb_edges.csv`, `suppfig5_source.csv` |
| Supplementary Figure S6 | `fig5_source.csv`, `forward_local_edges.csv`, `interaction_global_scale.csv`, `network_whradjbmi.csv`, `tpmi_bbj_eur_comparison.csv` |
| Supplementary Figure S7 | `fig1_staging_stat.csv`, `fig2_mediation.csv`, `mvmr_apob.csv`, `mvmr_lipid_fulldensity.csv` |
| Supplementary Tables S1–S22 (Additional file 3) | `edges_standardised.csv`, `koges_triangulation.csv`, `steiger_lor.csv`, `network_eas_meta_fixed.csv`, `network_eas_meta_random.csv`, `renal_interaction.csv` (plus the figure files above) |

## Not shipped as files
Per-edge pipeline intermediates (the clumped instrument list for each exposure and the harmonised
exposure–outcome file for each edge) are inputs to the harmonisation step described in the Methods
and in the Supplementary Figure S3/S4 legends. They are not shipped, because they are per-trait
extracts of third-party GWAS summary statistics. The analysis code in the repository named in the
Declarations reproduces them from the source summary statistics listed in Supplementary Table S1,
which are not redistributed.

## Reading note
`fig2_mediation.csv` and `mediation_covariance_sensitivity.csv` carry the T2D mediated fraction as a point value because the computation produces one. The
paper reports the T2D fraction as an interval only, because it is too dependent on the unidentified
instrument covariance to reduce to a point value (Results; Figure 2 legend).
