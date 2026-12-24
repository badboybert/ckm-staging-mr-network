# Source data manifest

The 80 derived files in `source_data/` that the manuscript's figures and supplementary tables are drawn from, each with the deposited scripts that read it. The list is derived from the files the figure scripts read, so it cannot fall out of step with them. Each file is identical to the file of the same name under `code/results/` or `code/figures/` where the deposit also holds one there.

| Source-data file | Read by |
|---|---|
| `cause_headline.csv` | `code/figures/fig3.R` |
| `cause_negcontrol_pairs.csv` | `code/figures/fig3.R` |
| `condF_v48.csv` | `code/figures/prep_fig2.py`, `code/figures/prep_fig_pathways.py` |
| `eas_hf_table.csv` | `code/figures/prep_fig4.py` |
| `edges_standardised.csv` | Supplementary Tables (no figure script reads it) |
| `eur_vs_eas_comparison.csv` | `code/figures/prep_fig5.py`, `code/figures/suppfig10.R` |
| `fig1_bootstrap.csv` | `code/figures/prep_newpanels.py` |
| `fig1_bootstrap_v48.csv` | `code/figures/prep_fig1_calibration.py` |
| `fig1_cac_staging.csv` | `code/figures/prep_newpanels.py`, `code/figures/suppfig8.R` |
| `fig1_calibration.csv` | `code/figures/fig1.R`, `code/figures/prep_fig1_calibration.py`, `code/figures/prep_graphical_abstract.py` |
| `fig1_calibration_nulls.csv` | `code/figures/fig1.R`, `code/figures/prep_fig1_calibration.py` |
| `fig1_constrained_nulls.csv` | `code/figures/prep_newpanels.py`, `code/figures/suppfig9.R` |
| `fig1_edges.csv` | `code/figures/fig1.R`, `code/figures/fig2.R`, `code/figures/prep_fig1.py` |
| `fig1_loo.csv` | `code/figures/prep_newpanels.py` |
| `fig1_null_robustness.csv` | `code/figures/prep_newpanels.py` |
| `fig1_permnull.csv` | `code/figures/prep_fig1.py`, `code/figures/suppfig10.R`, `code/figures/suppfig8.R`, `code/figures/suppfig9.R` |
| `fig1_poscontrols.csv` | `code/figures/prep_fig1.py` |
| `fig1_staging_stat.csv` | `code/figures/fig6.R`, `code/figures/prep_fig1.py`, `code/figures/prep_fig1_calibration.py`, `code/figures/prep_fig4.py`, `code/figures/suppfig10.R`, `code/figures/suppfig8.R`, `code/figures/suppfig9.R` |
| `fig2_b_components.csv` | `code/figures/fig2.R`, `code/figures/prep_fig2.py` |
| `fig2_c_share.csv` | `code/figures/fig2.R`, `code/figures/prep_fig2.py`, `code/figures/prep_fig_pathways.py`, `code/figures/prep_graphical_abstract.py` |
| `fig2_d_sources.csv` | `code/figures/fig2.R`, `code/figures/prep_fig2.py` |
| `fig2_e_subtype.csv` | `code/figures/fig2.R`, `code/figures/prep_fig2.py` |
| `fig2_f_estimators.csv` | `code/figures/fig2.R`, `code/figures/prep_fig2.py` |
| `fig2_mediation.csv` | `code/figures/fig6.R`, `code/figures/prep_newpanels.py` |
| `fig3_h5_estimators.csv` | `code/figures/fig3.R`, `code/figures/prep_newpanels.py` |
| `fig4_a_conditional.csv` | `code/figures/fig4.R`, `code/figures/prep_fig4.py`, `code/figures/prep_graphical_abstract.py` |
| `fig4_b_contrast.csv` | `code/figures/fig4.R`, `code/figures/prep_fig4.py` |
| `fig4_b_univariable.csv` | `code/figures/fig4.R`, `code/figures/prep_fig4.py` |
| `fig4_c_sbp_ckd.csv` | `code/figures/fig4.R`, `code/figures/prep_fig4.py` |
| `fig4_comparators.csv` | `code/figures/prep_fig4.py` |
| `fig4_d_portability.csv` | `code/figures/fig4.R`, `code/figures/prep_fig4.py` |
| `fig4_portability.csv` | `code/figures/prep_fig4.py`, `code/figures/prep_newpanels.py` |
| `fig4_portability_meta.csv` | `code/figures/fig4.R`, `code/figures/prep_fig4.py`, `code/figures/prep_newpanels.py` |
| `fig5_interaction.csv` | `code/figures/prep_newpanels.py` |
| `fig5_source.csv` | `code/figures/fig5.R`, `code/figures/prep_fig5.py` |
| `forward_local_edges.csv` | `code/figures/fig3.R`, `code/figures/fig5.R`, `code/figures/prep_fig2.py`, `code/figures/prep_fig_pathways.py`, `code/figures/suppfig1.R`, `code/figures/suppfig2.R`, `code/figures/suppfig3.R`, `code/figures/suppfig4.R`, `code/figures/suppfig5.R`, `code/figures/suppfig6_staging_null.py`, `code/figures/suppfig9.R` |
| `ga_strings.csv` | `code/figures/prep_graphical_abstract.py` |
| `hf_subtype_heterogeneity.csv` | `code/figures/prep_fig2.py` |
| `interaction_global_scale.csv` | `code/figures/prep_newpanels.py` |
| `interaction_global_scale_v48.csv` | `code/figures/fig5.R`, `code/figures/prep_fig4.py`, `code/figures/suppfig10.R` |
| `koges_dm_bmi_persnp_wald.csv` | `code/figures/prep_fig5.py` |
| `koges_triangulation.csv` | `code/figures/prep_fig5.py` |
| `leaveoneout_headline.csv` | `code/figures/suppfig4.R` |
| `mediation_covariance_sensitivity.csv` | `code/figures/prep_fig2.py`, `code/figures/prep_fig_pathways.py`, `code/figures/prep_newpanels.py` |
| `mediation_noukb.csv` | `code/figures/prep_fig2.py` |
| `mrpresso_headline.csv` | `code/figures/fig3.R` |
| `mvmr_apob.csv` | `code/figures/fig3.R`, `code/figures/fig6.R` |
| `mvmr_cascade.csv` | `code/figures/prep_fig2.py` |
| `mvmr_eas_hf.csv` | `code/figures/prep_fig4.py` |
| `mvmr_eas_hf_mediation.csv` | Supplementary Tables (no figure script reads it) |
| `mvmr_hf_noukb.csv` | `code/figures/prep_fig2.py` |
| `mvmr_koges_hf.csv` | `code/figures/prep_fig4.py` |
| `mvmr_lipid_fulldensity.csv` | `code/figures/fig3.R`, `code/figures/fig6.R` |
| `mvmr_robust.csv` | `code/figures/prep_fig2.py` |
| `mvmr_robust_v48.csv` | `code/figures/prep_fig2.py`, `code/figures/prep_fig4.py`, `code/figures/prep_fig_pathways.py` |
| `network_ckd.csv` | `code/figures/prep_fig4.py` |
| `network_crosscohort_bbj_tpmi.csv` | `code/figures/prep_fig4.py` |
| `network_eas_edges.csv` | `code/figures/prep_fig4.py`, `code/figures/prep_fig5.py`, `code/figures/suppfig6_staging_null.py` |
| `network_eas_meta_fixed.csv` | `code/figures/prep_fig5.py` |
| `network_eas_meta_random.csv` | `code/figures/prep_fig5.py` |
| `network_hfsubtypes_allcause.csv` | `code/figures/prep_fig2.py` |
| `network_tpmi_full.csv` | `code/figures/prep_fig4.py`, `code/figures/prep_fig5.py`, `code/figures/suppfig6_staging_null.py` |
| `network_whr_unadj_v48.csv` | Supplementary Tables (no figure script reads it) |
| `network_whradjbmi.csv` | `code/figures/fig5.R` |
| `renal_contrast.csv` | `code/figures/prep_fig5.py`, `code/figures/prep_newpanels.py` |
| `renal_interaction.csv` | Supplementary Tables (no figure script reads it) |
| `renal_prior_comparison_v48.csv` | `code/figures/prep_fig4.py` |
| `sensitivity_noukb_edges.csv` | `code/figures/suppfig5.R` |
| `staging_degree_bounds.csv` | `code/figures/prep_fig1_calibration.py` |
| `staging_degree_null.csv` | `code/figures/prep_fig1_calibration.py`, `code/figures/prep_fig4.py`, `code/figures/prep_graphical_abstract.py` |
| `staging_ledger_native.csv` | `code/figures/suppfig9.R` |
| `steiger_lor.csv` | Supplementary Tables (no figure script reads it) |
| `subtype_cad_share.csv` | `code/figures/prep_fig2.py` |
| `suppfig3_scatter.csv` | `code/figures/fig3.R`, `code/figures/suppfig3.R` |
| `suppfig3_slopes.csv` | `code/figures/fig3.R`, `code/figures/suppfig3.R` |
| `suppfig5_source.csv` | `code/figures/suppfig5.R` |
| `suppfig6_null_BBJ.csv` | `code/figures/suppfig10.R` |
| `suppfig6_null_TPMI.csv` | `code/figures/suppfig10.R` |
| `suppfig6_observed.csv` | `code/figures/prep_fig4.py`, `code/figures/suppfig10.R`, `code/figures/suppfig6_staging_null.py` |
| `tpmi_bbj_eur_comparison.csv` | `code/figures/fig5.R` |

## Figure 5

Figure 5's inputs are the pathway-model tables under `code/results/v48/mech1221/`, read by `code/figures/prep_fig_pathways.py`:

- `code/results/v48/mech1221/A_EAS_fit.csv`
- `code/results/v48/mech1221/A_EAS_gates.md`
- `code/results/v48/mech1221/A_EAS_shares_sanderson.csv`
- `code/results/v48/mech1221/A_EUR_shares.csv`
