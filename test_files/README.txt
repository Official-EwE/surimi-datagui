README — EU DCF Catches (2013-2023)
===================================================================

Title
-----
FDI Catches by country 2013-2023.


Summary
-------
The FDI Catches by country 2013-2023.csv contains catch data provided by EU Member States (for years 2013-2023) in the context of the 2024 DCF Fisheries Dependent Information (FDI) data call.
Catch data (landings weight in tonnes, landings value in euro and discards weight in tonnes) are provided at country level, for this reason confidential data are not shown, the placeholder C is used instead.
Please note that:
- The regions 71, 77, 81, 87 and 88 are grouped and named Pacific Ocean;
- The regions 51 and 57 are grouped and named Indian Ocean.

Detailed information about the data requested in the context of the FDI data call is available on the DCF website https://dcf.ec.europa.eu/data-calls

Information about the quality of the data can be found in the report from the STECF EWG 24-11 available at https://stecf.ec.europa.eu/reports/fisheries-dependent-information-reports

Disclaimer
Discard amounts in the catch data are scientific discard estimates based on National sampling programmes that do not support the level of disaggregation requested by the FDI data call.
The quality of discard estimates cannot be assured and should be used with caution, as these estimates might be uncertain and biased.
The United Kingdom data are only available for years 2014-2020.


Provenance
---------------
- Data source: FDI data
  Downloaded from FDI | https://stecf.ec.europa.eu/data-dissemination/fdi_en

Temporal & Spatial Coverage
---------------------------
- Years: 2013-2023.
- Area: European Member State.

Methodology (Processing Overview)
---------------------------------
1) Acquisition: Download the Catch from 2013 to 2023 dataset from FDI.
2) Harmonisation:
   - Combine all the years into one specific file.
   - Species identifiers joined from ASFIS (alpha-3 code, taxonomic code).
   - Geographic attributes  as FAO Area/Subarea/Division and names.
   - Add description columns for Fishing tech, Gear type, Geographic indicator.	


Schema 
-------------------
Columns :
1. COUNTRY: According to the code list provided in Appendix 1; missing values not allowed.
2. YEAR: Four digits (e.g. 2019); missing values not allowed.
3. QUARTER: 1, 2, 3 or 4; missing values not allowed.
4. VESSEL_LENGTH: According to the code list provided in Appendix 2; ‘NK’ if not known.
5. FISHING_TECH: According to the code list provided in Appendix 3; missing values not allowed.
6. GEAR_TYPE: According to the code list provided in Appendix 4; ‘NK’ if not known.
7. TARGET_ASSEMBLAGE: According to the code list provided in Appendix 5; ‘NK’ if not known.
8. MESH_SIZE_RANGE: According to the code list provided in Appendix 6; ‘NK’ if not known.
9. METIER: According to Appendix 7; ‘NK’ if not known.
10. METIER_7: According to Appendix 7; ‘NK’ if not known (for tuna fisheries) or ‘NA’ if not applicable (for all other fisheries than tuna fisheries) should be used.
11. DOMAIN_DISCARDS: Text in format specified in Appendix 8; ‘NK’ if not known
12. DOMAIN_LANDINGS: Text in format specified in Appendix 8; ‘NK’ if not known.
13. SUPRA_REGION: According to the code list in Appendix 9; missing values not allowed.
14. SUB_REGION: According to the code list in Appendix 9; ‘NK’ if not known.
15. EEZ_INDICATOR: According to the code list in Appendix 9; ‘NK’ can be use only when also the sub-region is not known.
16. GEO_INDICATOR: According to the code list in Appendix 10.
17. NEP_SUB_REGION: Functional Units (FUs) according to the list in Appendix 9; ‘NK’ if not known or ‘NA’ if not applicable. This variable is asked only for Nephrops norvegicus catches.
18. SPECON_TECH: Specific conditions related to technical measures according to Appendix 11; ‘NK’ if not known or ‘NA’ if not applicable.
19. DEEP: ‘DEEP’ or ‘NA’ (i.e. the trips considered as deep fishing trips, see the definition on the second page of the Annex, should be indicated with ‘DEEP’).
20. SPECIES: According to the FAO 3-alpha code list, see Appendix 12; missing values not allowed.
21. TOTWGHTLANDG: Estimated landings in tonnes (live weight) [precision to 3 digits after the decimal], including landings below minimum conservation reference size (MCRS); missing values not allowed.
22. TOTVALLANDG: Estimated total value of the landings in euro; ‘NK’ if not known.
23. DISCARDS: Estimated discards in tonnes [precision to 3 digits after the decimal]; ‘NK’ if not known.
24. CONFIDENTIAL: [1 character] Accepted values: ‘A’ (all), ‘N’ (none), ‘W’ (weight), ‘V’ (value); missing values not allowed. When the value ‘W’ is used, values in fields TOTWGHTLANDG and DISCARDS are considered confidential.


Citation

Scientific, Technical and Economic Committee for Fisheries (STECF) Evaluation of Fisheries Dependent Information (FDI) for EU Fleets (STECF 24-11), Zanzi, A., Motova-Surmava, A. and Hekim, Z. editor(s), Publications Office of the European Union, Luxembourg, 2025, https://data.europa.eu/doi/10.2760/3446647, JRC140593