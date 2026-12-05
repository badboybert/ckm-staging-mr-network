# Source data manifest

Every source-data file shipped with the manuscript as Additional file 4, with the display
item it backs. The map is derived from the files each figure is drawn from, so it cannot fall
out of step with the figures.

| Display item | Source-data file(s) |
|---|---|
| Figure 1 | `fig1_calibration.csv`, `fig1_calibration_nulls.csv`, `fig1_edges.csv` |
| Figure 1 (panel data preparation) | `fig1_edges.csv`, `fig1_permnull.csv`, `fig1_poscontrols.csv`, `fig1_staging_stat.csv` |
| Figure 1c and 1d (panel data preparation) | `fig1_bootstrap_v48.csv`, `fig1_calibration.csv`, `fig1_calibration_nulls.csv`, `fig1_staging_stat.csv`, `staging_degree_bounds.csv`, `staging_degree_null.csv` |
| Figure 2 | `fig1_edges.csv`, `fig2_b_components.csv`, `fig2_c_share.csv`, `fig2_d_sources.csv`, `fig2_e_subtype.csv`, `fig2_f_estimators.csv` |
| Figure 2 (panel data preparation) | `condF_v48.csv`, `fig2_b_components.csv`, `fig2_c_share.csv`, `fig2_d_sources.csv`, `fig2_e_subtype.csv`, `fig2_f_estimators.csv`, `forward_local_edges.csv`, `hf_subtype_heterogeneity.csv`, `mediation_covariance_sensitivity.csv`, `mediation_noukb.csv`, `mvmr_cascade.csv`, `mvmr_hf_noukb.csv`, `mvmr_robust.csv`, `mvmr_robust_v48.csv`, `network_hfsubtypes_allcause.csv`, `subtype_cad_share.csv` |
| Figure 3 | `cause_headline.csv`, `cause_negcontrol_pairs.csv`, `fig3_h5_estimators.csv`, `forward_local_edges.csv`, `mrpresso_headline.csv`, `mvmr_apob.csv`, `mvmr_lipid_fulldensity.csv`, `suppfig3_scatter.csv`, `suppfig3_slopes.csv` |
| Figure 4 | `fig4_a_conditional.csv`, `fig4_b_contrast.csv`, `fig4_b_univariable.csv`, `fig4_c_sbp_ckd.csv`, `fig4_d_portability.csv`, `fig4_portability_meta.csv` |
| Figure 4; Supplementary Figures S7, S8, S9 and S10 (panel data preparation) | `eas_hf_table.csv`, `fig1_staging_stat.csv`, `fig4_a_conditional.csv`, `fig4_b_contrast.csv`, `fig4_b_univariable.csv`, `fig4_c_sbp_ckd.csv`, `fig4_comparators.csv`, `fig4_d_portability.csv`, `fig4_portability.csv`, `fig4_portability_meta.csv`, `interaction_global_scale_v48.csv`, `mvmr_eas_hf.csv`, `mvmr_koges_hf.csv`, `mvmr_robust_v48.csv`, `network_ckd.csv`, `network_crosscohort_bbj_tpmi.csv`, `network_eas_edges.csv`, `network_tpmi_full.csv`, `renal_prior_comparison_v48.csv`, `staging_degree_null.csv`, `suppfig6_observed.csv` |
| Figures 1, 2 and 4 (panel data preparation) | `fig1_calibration.csv`, `fig2_c_share.csv`, `fig4_a_conditional.csv`, `ga_strings.csv`, `staging_degree_null.csv` |
| Figures 3 and 4; Supplementary Figures S7, S8 and S9 (panel data preparation) | `fig1_bootstrap.csv`, `fig1_cac_staging.csv`, `fig1_constrained_nulls.csv`, `fig1_loo.csv`, `fig1_null_robustness.csv`, `fig2_mediation.csv`, `fig3_h5_estimators.csv`, `fig4_portability.csv`, `fig4_portability_meta.csv`, `fig5_interaction.csv`, `interaction_global_scale.csv`, `mediation_covariance_sensitivity.csv`, `renal_contrast.csv` |
| Supplementary Figure S1 | `forward_local_edges.csv` |
| Supplementary Figure S10 | `eur_vs_eas_comparison.csv`, `fig1_permnull.csv`, `fig1_staging_stat.csv`, `interaction_global_scale_v48.csv`, `suppfig6_null_BBJ.csv`, `suppfig6_null_TPMI.csv`, `suppfig6_observed.csv` |
| Supplementary Figure S10b (staging permutation nulls) | `forward_local_edges.csv`, `network_eas_edges.csv`, `network_tpmi_full.csv`, `suppfig6_observed.csv` |
| Supplementary Figure S2 | `forward_local_edges.csv` |
| Supplementary Figure S3 | `forward_local_edges.csv`, `suppfig3_scatter.csv`, `suppfig3_slopes.csv` |
| Supplementary Figure S4 | `forward_local_edges.csv`, `leaveoneout_headline.csv` |
| Supplementary Figure S5 | `forward_local_edges.csv`, `sensitivity_noukb_edges.csv`, `suppfig5_source.csv` |
| Supplementary Figure S6 | `fig5_source.csv`, `forward_local_edges.csv`, `interaction_global_scale_v48.csv`, `network_whradjbmi.csv`, `tpmi_bbj_eur_comparison.csv` |
| Supplementary Figure S6 (panel data preparation) | `eur_vs_eas_comparison.csv`, `fig5_source.csv`, `koges_dm_bmi_persnp_wald.csv`, `koges_triangulation.csv`, `network_eas_edges.csv`, `network_eas_meta_fixed.csv`, `network_eas_meta_random.csv`, `network_tpmi_full.csv`, `renal_contrast.csv` |
| Supplementary Figure S7 | `fig1_staging_stat.csv`, `fig2_mediation.csv`, `mvmr_apob.csv`, `mvmr_lipid_fulldensity.csv` |
| Supplementary Figure S8 | `fig1_cac_staging.csv`, `fig1_permnull.csv`, `fig1_staging_stat.csv` |
| Supplementary Figure S9 | `fig1_constrained_nulls.csv`, `fig1_permnull.csv`, `fig1_staging_stat.csv`, `forward_local_edges.csv`, `staging_ledger_native.csv` |
| Supplementary Tables S1–S23 (Additional file 3) | `edges_standardised.csv`, `koges_triangulation.csv`, `steiger_lor.csv`, `network_eas_meta_fixed.csv`, `network_eas_meta_random.csv`, `renal_interaction.csv`, `mvmr_eas_hf_mediation.csv`, `network_whr_unadj_v48.csv` (plus the figure files above) |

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

In `fig2_mediation.csv`, `mediation_noukb.csv`, `mvmr_cascade.csv`, `mvmr_robust.csv`, `mvmr_robust_v48.csv`, `mvmr_hf_noukb.csv`, `mvmr_apob.csv` and `mvmr_lipid_fulldensity.csv`, the multivariable IVW *P* values are those of the fitted
regression (t distribution). The paper prints two-sided normal-theory *P* values computed from each estimate and its
standard error (Methods), so the two can differ, most for very small values: for BMI's direct effect on heart failure
the text prints 2.7 × 10⁻⁴⁰ and the files carry 1.3 × 10⁻³¹.

`fig1_bootstrap.csv` holds an earlier bootstrap of the staging concordance that resampled edges (0.815–1.0),
which the paper no longer reports; the interval it reports resamples nodes and is in `fig1_bootstrap_v48.csv`
(0.775–1.000).
