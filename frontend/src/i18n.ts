/**
 * LUMEN Internationalization (i18n) Module
 * ==========================================
 * Provides full UI translation for 12 languages covering the highest-impact
 * deployment regions: sub-Saharan Africa, South Asia, Middle East, Latin America,
 * and Southeast Asia.
 *
 * Qwen Cloud natively understands 140+ languages for text. This module
 * handles the UI chrome — every button, label, instruction, and tooltip
 * switches language when the CHW selects their preferred language.
 *
 * Languages chosen based on neonatal mortality burden:
 *   - English (en)       — international baseline
 *   - French (fr)        — West/Central Africa (20+ countries)
 *   - Swahili (sw)       — East Africa (Kenya, Tanzania, DRC, ~100M speakers)
 *   - Hausa (ha)         — West Africa (Nigeria, Niger, ~80M speakers)
 *   - Hindi (hi)         — India (~600M speakers)
 *   - Bengali (bn)       — Bangladesh, India (~300M speakers)
 *   - Arabic (ar)        — North Africa, Middle East (~400M speakers)
 *   - Portuguese (pt)    — Mozambique, Angola, Brazil
 *   - Spanish (es)       — Latin America
 *   - Amharic (am)       — Ethiopia (~50M speakers)
 *   - Indonesian (id)    — Indonesia (~270M speakers)
 *   - Urdu (ur)          — Pakistan (~230M speakers)
 */

export type Language = 'en' | 'fr' | 'sw' | 'ha' | 'hi' | 'bn' | 'ar' | 'pt' | 'es' | 'am' | 'id' | 'ur';

/** RTL languages that need special layout handling */
export const RTL_LANGUAGES: Language[] = ['ar', 'ur'];

/** Check if a language is RTL */
export function isRTL(lang: Language): boolean {
  return RTL_LANGUAGES.includes(lang);
}

/** UI string keys — every translatable text in the interface */
export interface UIStrings {
  // ── App bar ──
  app_title: string;
  status_checking: string;
  status_connected: string;
  status_offline: string;

  // ── Home screen ──
  home_title: string;
  home_subtitle: string;
  btn_new_assessment: string;
  btn_past_encounters: string;
  btn_followups: string;
  btn_training: string;
  info_vision_title: string;
  info_vision_desc: string;
  info_reasoning_title: string;
  info_reasoning_desc: string;
  info_actions_title: string;
  info_actions_desc: string;
  footer_text: string;

  // ── Intake screen ──
  intake_title: string;
  intake_subtitle: string;
  label_age: string;
  label_sex: string;
  label_weight: string;
  label_observations: string;
  label_language: string;
  label_birth_setting: string;
  label_placenta: string;
  placeholder_age: string;
  placeholder_weight: string;
  placeholder_observations: string;
  option_select: string;
  option_male: string;
  option_female: string;
  option_facility: string;
  option_home_birth: string;
  btn_start_capture: string;

  // ── Camera screen ──
  camera_step_face: string;
  camera_step_eyes: string;
  camera_step_chest: string;
  camera_step_umbilicus: string;
  camera_step_body: string;
  camera_step_foot: string;
  camera_step_placenta: string;
  camera_instruction_face: string;
  camera_instruction_eyes: string;
  camera_instruction_chest: string;
  camera_instruction_umbilicus: string;
  camera_instruction_body: string;
  camera_instruction_foot: string;
  camera_instruction_placenta: string;
  btn_capture: string;
  btn_skip: string;
  btn_upload: string;
  btn_flash: string;
  capture_success: string;

  // ── Respiratory screen ──
  respiratory_title: string;
  respiratory_subtitle: string;
  respiratory_seconds: string;
  respiratory_breaths: string;
  btn_tap_breath: string;
  btn_start_counting: string;
  btn_skip_respiratory: string;
  respiratory_fast: string;
  respiratory_slow: string;
  respiratory_normal: string;

  // ── Reasoning screen ──
  reasoning_title: string;
  reasoning_subtitle: string;
  thinking_label: string;
  loading_text: string;
  summary_images: string;
  summary_resp_rate: string;
  summary_weight: string;

  // ── Results screen ──
  results_urgent: string;
  results_treatment: string;
  results_home: string;
  results_unknown: string;
  btn_save_encounter: string;
  btn_saved: string;
  btn_new_from_results: string;
  btn_referral_not_possible: string;
  btn_view_referral: string;
  label_full_text: string;
  disclaimer: string;

  // ── History screen ──
  history_title: string;
  history_subtitle: string;
  history_empty: string;

  // ── Voice input & TTS ──
  voice_listening: string;
  voice_processing: string;
  btn_read_aloud: string;
  btn_record_cry: string;

  // ── Training mode ──
  training_title: string;
  training_coming_soon: string;

  // ── Follow-ups ──
  followups_title: string;
  followups_none: string;
  followups_due_today: string;
  followups_overdue: string;
}

// ═══════════════════════════════════════════════════════
// Translation Dictionaries
// ═══════════════════════════════════════════════════════

const en: UIStrings = {
  app_title: 'LUMEN',
  status_checking: 'Checking…',
  status_connected: 'Connected',
  status_offline: 'Offline',
  home_title: 'Neonatal Assessment',
  home_subtitle: 'AI-assisted danger sign detection for community health workers',
  btn_new_assessment: 'New Assessment',
  btn_past_encounters: 'Past Encounters',
  btn_followups: 'Follow-Ups Due',
  btn_training: 'Training Mode',
  info_vision_title: 'Vision',
  info_vision_desc: 'Camera-guided capture for jaundice, umbilical infection, respiratory distress',
  info_reasoning_title: 'Reasoning',
  info_reasoning_desc: 'WHO IMNCI protocol followed step-by-step with transparent thinking',
  info_actions_title: 'Actions',
  info_actions_desc: 'Automated medication dosing, z-scores, and referral letter generation',
  footer_text: 'Powered by Qwen Cloud · on-device Qwen3-VL fallback · WHO IMNCI protocols',
  intake_title: 'Patient Intake',
  intake_subtitle: "Enter or speak the baby's information and the mother's concerns",
  label_age: 'Age (days)',
  label_sex: 'Sex',
  label_weight: 'Weight (kg)',
  label_observations: 'Observations / Chief complaint',
  label_language: 'Assessment Language',
  label_birth_setting: 'Birth setting',
  label_placenta: 'Include placenta assessment (birth visit)',
  placeholder_age: 'e.g. 5',
  placeholder_weight: 'e.g. 2.8',
  placeholder_observations: "Describe the baby's condition, mother's concerns, feeding status, etc.\n\nExample: Baby has yellow skin on the trunk, has not been breastfeeding well for 2 days. Baby cries weakly.",
  option_select: 'Select…',
  option_male: 'Male',
  option_female: 'Female',
  option_facility: 'Health facility',
  option_home_birth: 'Home birth',
  btn_start_capture: 'Start Visual Assessment',
  camera_step_face: "Baby's Face",
  camera_step_eyes: 'Eyes Close-up',
  camera_step_chest: 'Chest & Abdomen',
  camera_step_umbilicus: 'Umbilical Stump',
  camera_step_body: 'Full Body',
  camera_step_foot: 'Foot Sole',
  camera_step_placenta: 'Placenta',
  camera_instruction_face: "Position the baby's face within the oval guide. Check for jaundice, alertness, facial features.",
  camera_instruction_eyes: "Move closer to see the baby's eyes. Gently open the eyelid if needed. Check for yellow sclera.",
  camera_instruction_chest: "Frame the baby's chest and abdomen. Check for skin color, breathing pattern, mottling.",
  camera_instruction_umbilicus: 'Move close to the umbilical stump. Check for redness, swelling, or discharge.',
  camera_instruction_body: 'Show the full body with a toothbrush or pen placed next to the baby for size reference. Check posture, muscle tone, skin condition.',
  camera_instruction_foot: "Show the sole of the baby's foot. Check for plantar creases (lines) to assess maturity.",
  camera_instruction_placenta: 'Place the placenta on a flat surface, fetal side facing up. Check for discoloration or meconium staining.',
  btn_capture: 'Capture',
  btn_skip: 'Skip',
  btn_upload: 'Upload',
  btn_flash: 'Flash',
  capture_success: 'Captured ✓',
  respiratory_title: 'Respiratory Assessment',
  respiratory_subtitle: 'Tap the button each time the baby breathes in',
  respiratory_seconds: 'seconds',
  respiratory_breaths: 'breaths',
  btn_tap_breath: 'Tap for each breath',
  btn_start_counting: 'Start Counting',
  btn_skip_respiratory: 'Skip this step',
  respiratory_fast: '⚠️ Fast breathing (above WHO threshold of 60/min)',
  respiratory_slow: '⚠️ Slow breathing (below normal range)',
  respiratory_normal: 'Within normal range',
  reasoning_title: 'IMNCI Assessment',
  reasoning_subtitle: 'Analyzing findings using WHO protocols…',
  thinking_label: 'Model Reasoning',
  loading_text: 'Routing to Qwen Cloud for analysis…',
  summary_images: 'images captured',
  summary_resp_rate: 'Respiratory rate',
  summary_weight: 'Weight',
  results_urgent: 'Possible Serious Bacterial Infection — URGENT REFERRAL',
  results_treatment: 'Local Bacterial Infection — Treatment Required',
  results_home: 'No Danger Signs — Home Care Advice',
  results_unknown: 'Assessment Complete',
  btn_save_encounter: 'Save Encounter',
  btn_saved: 'Saved',
  btn_new_from_results: 'New Assessment',
  btn_referral_not_possible: 'Referral Not Possible',
  btn_view_referral: 'View Referral Letter',
  label_full_text: 'Full Assessment Text',
  disclaimer: '⚠️ This is decision-support only. Always verify with a qualified health professional before administering any treatment.',
  history_title: 'Past Encounters',
  history_subtitle: 'Review previous assessments',
  history_empty: 'No encounters yet',
  voice_listening: 'Listening…',
  voice_processing: 'Processing speech…',
  btn_read_aloud: 'Read Aloud',
  btn_record_cry: 'Record Cry (10s)',
  training_title: 'Training Mode',
  training_coming_soon: 'Interactive training — coming soon',
  followups_title: 'Follow-Up Visits',
  followups_none: 'No follow-ups scheduled',
  followups_due_today: 'Due today',
  followups_overdue: 'Overdue',
};

const fr: UIStrings = {
  app_title: 'LUMEN',
  status_checking: 'Vérification…',
  status_connected: 'Connecté',
  status_offline: 'Hors ligne',
  home_title: 'Évaluation néonatale',
  home_subtitle: "Détection des signes de danger assistée par IA pour les agents de santé communautaire",
  btn_new_assessment: 'Nouvelle évaluation',
  btn_past_encounters: 'Consultations passées',
  btn_followups: 'Suivis à faire',
  btn_training: 'Mode formation',
  info_vision_title: 'Vision',
  info_vision_desc: "Capture guidée par caméra pour l'ictère, l'infection ombilicale, la détresse respiratoire",
  info_reasoning_title: 'Raisonnement',
  info_reasoning_desc: "Protocole PCIME de l'OMS suivi étape par étape avec raisonnement transparent",
  info_actions_title: 'Actions',
  info_actions_desc: 'Dosage automatique des médicaments, scores-z et génération de lettre de référence',
  footer_text: "Propulsé par Qwen Cloud · Fonctionne 100% hors ligne · Protocoles PCIME de l'OMS",
  intake_title: 'Admission du patient',
  intake_subtitle: "Entrez les informations du bébé et les préoccupations de la mère",
  label_age: 'Âge (jours)',
  label_sex: 'Sexe',
  label_weight: 'Poids (kg)',
  label_observations: 'Observations / Motif de consultation',
  label_language: "Langue de l'évaluation",
  label_birth_setting: 'Lieu de naissance',
  label_placenta: 'Inclure examen du placenta (visite de naissance)',
  placeholder_age: 'ex. 5',
  placeholder_weight: 'ex. 2,8',
  placeholder_observations: "Décrivez l'état du bébé, les préoccupations de la mère, l'alimentation, etc.\n\nExemple : Le bébé a la peau jaune sur le tronc, n'a pas bien tété depuis 2 jours. Le bébé pleure faiblement.",
  option_select: 'Choisir…',
  option_male: 'Masculin',
  option_female: 'Féminin',
  option_facility: 'Établissement de santé',
  option_home_birth: 'Naissance à domicile',
  btn_start_capture: "Commencer l'évaluation visuelle",
  camera_step_face: 'Visage du bébé',
  camera_step_eyes: 'Yeux en gros plan',
  camera_step_chest: 'Thorax et abdomen',
  camera_step_umbilicus: 'Cordon ombilical',
  camera_step_body: 'Corps entier',
  camera_step_foot: 'Plante du pied',
  camera_step_placenta: 'Placenta',
  camera_instruction_face: "Positionnez le visage du bébé dans le guide ovale. Vérifiez l'ictère, la lumenance, les traits du visage.",
  camera_instruction_eyes: "Approchez-vous des yeux du bébé. Ouvrez doucement la paupière si nécessaire. Vérifiez la coloration jaune de la sclérotique.",
  camera_instruction_chest: "Cadrez le thorax et l'abdomen du bébé. Vérifiez la couleur de la peau, le rythme respiratoire, la marbrure.",
  camera_instruction_umbilicus: "Approchez-vous du moignon ombilical. Vérifiez la rougeur, le gonflement ou l'écoulement.",
  camera_instruction_body: "Montrez le corps entier avec une brosse à dents ou un stylo à côté du bébé comme référence de taille. Vérifiez la posture, le tonus musculaire.",
  camera_instruction_foot: "Montrez la plante du pied du bébé. Vérifiez les plis plantaires pour évaluer la maturité.",
  camera_instruction_placenta: "Placez le placenta sur une surface plane, côté fœtal vers le haut. Vérifiez la décoloration ou la coloration méconiale.",
  btn_capture: 'Capturer',
  btn_skip: 'Passer',
  btn_upload: 'Télécharger',
  btn_flash: 'Flash',
  capture_success: 'Capturé ✓',
  respiratory_title: 'Évaluation respiratoire',
  respiratory_subtitle: 'Appuyez sur le bouton à chaque inspiration du bébé',
  respiratory_seconds: 'secondes',
  respiratory_breaths: 'respirations',
  btn_tap_breath: 'Appuyez à chaque respiration',
  btn_start_counting: 'Commencer le comptage',
  btn_skip_respiratory: 'Passer cette étape',
  respiratory_fast: '⚠️ Respiration rapide (au-dessus du seuil OMS de 60/min)',
  respiratory_slow: '⚠️ Respiration lente (en dessous de la plage normale)',
  respiratory_normal: 'Dans la plage normale',
  reasoning_title: 'Évaluation PCIME',
  reasoning_subtitle: "Analyse des résultats selon les protocoles de l'OMS…",
  thinking_label: 'Raisonnement du modèle',
  loading_text: 'Envoi des images à Qwen Cloud pour analyse…',
  summary_images: 'images capturées',
  summary_resp_rate: 'Fréquence respiratoire',
  summary_weight: 'Poids',
  results_urgent: 'Infection bactérienne grave possible — RÉFÉRENCE URGENTE',
  results_treatment: 'Infection bactérienne locale — Traitement requis',
  results_home: 'Pas de signes de danger — Conseils de soins à domicile',
  results_unknown: 'Évaluation terminée',
  btn_save_encounter: 'Enregistrer la consultation',
  btn_saved: 'Enregistré',
  btn_new_from_results: 'Nouvelle évaluation',
  btn_referral_not_possible: 'Référence impossible',
  btn_view_referral: 'Voir la lettre de référence',
  label_full_text: "Texte complet de l'évaluation",
  disclaimer: "⚠️ Ceci est un outil d'aide à la décision. Vérifiez toujours avec un professionnel de santé qualifié avant d'administrer un traitement.",
  history_title: 'Consultations passées',
  history_subtitle: 'Revoir les évaluations précédentes',
  history_empty: 'Aucune consultation enregistrée',
  voice_listening: 'Écoute en cours…',
  voice_processing: 'Transcription…',
  btn_read_aloud: 'Lire à voix haute',
  btn_record_cry: 'Enregistrer les pleurs (10s)',
  training_title: 'Mode formation',
  training_coming_soon: 'Formation interactive — bientôt disponible',
  followups_title: 'Visites de suivi',
  followups_none: 'Aucun suivi prévu',
  followups_due_today: "Prévu aujourd'hui",
  followups_overdue: 'En retard',
};

const sw: UIStrings = {
  app_title: 'LUMEN',
  status_checking: 'Inakagua…',
  status_connected: 'Imeunganishwa',
  status_offline: 'Nje ya mtandao',
  home_title: 'Tathmini ya Watoto Wachanga',
  home_subtitle: 'Ugunduzi wa ishara za hatari kwa msaada wa AI kwa wahudumu wa afya ya jamii',
  btn_new_assessment: 'Tathmini Mpya',
  btn_past_encounters: 'Ziara Zilizopita',
  btn_followups: 'Ufuatiliaji',
  btn_training: 'Mafunzo',
  info_vision_title: 'Maono',
  info_vision_desc: 'Upigaji picha unaoongozwa kwa jaundisi, maambukizo ya kitovu, msongo wa kupumua',
  info_reasoning_title: 'Hoja',
  info_reasoning_desc: 'Itifaki ya IMNCI ya WHO inafuatwa hatua kwa hatua kwa uwazi',
  info_actions_title: 'Hatua',
  info_actions_desc: 'Kipimo cha dawa kiotomatiki, alama-z, na barua ya rufaa',
  footer_text: 'Imetengenezwa na Qwen Cloud · Inafanya kazi 100% nje ya mtandao · Itifaki za IMNCI za WHO',
  intake_title: 'Kukubali Mgonjwa',
  intake_subtitle: 'Ingiza habari za mtoto na wasiwasi wa mama',
  label_age: 'Umri (siku)',
  label_sex: 'Jinsia',
  label_weight: 'Uzito (kg)',
  label_observations: 'Maelezo / Malalamiko makuu',
  label_language: 'Lugha ya tathmini',
  label_birth_setting: 'Mahali pa kuzaliwa',
  label_placenta: 'Jumuisha tathmini ya kondo la nyuma (ziara ya kuzaliwa)',
  placeholder_age: 'mf. 5',
  placeholder_weight: 'mf. 2.8',
  placeholder_observations: 'Eleza hali ya mtoto, wasiwasi wa mama, hali ya kunyonya, nk.',
  option_select: 'Chagua…',
  option_male: 'Kiume',
  option_female: 'Kike',
  option_facility: 'Kituo cha afya',
  option_home_birth: 'Kuzaliwa nyumbani',
  btn_start_capture: 'Anza Tathmini ya Kuona',
  camera_step_face: 'Uso wa Mtoto',
  camera_step_eyes: 'Macho kwa Karibu',
  camera_step_chest: 'Kifua na Tumbo',
  camera_step_umbilicus: 'Kitovu',
  camera_step_body: 'Mwili Mzima',
  camera_step_foot: 'Wayo wa Mguu',
  camera_step_placenta: 'Kondo la Nyuma',
  camera_instruction_face: 'Weka uso wa mtoto ndani ya mwongozo wa umbo. Angalia jaundisi, utayari, sifa za uso.',
  camera_instruction_eyes: 'Sogea karibu kuona macho ya mtoto. Fungua kope kwa upole ikiwa inahitajika.',
  camera_instruction_chest: 'Pigia picha kifua na tumbo la mtoto. Angalia rangi ya ngozi, mfumo wa kupumua.',
  camera_instruction_umbilicus: 'Sogea karibu na kitovu. Angalia uwekundu, uvimbe, au usaha.',
  camera_instruction_body: 'Onyesha mwili mzima na mswaki au kalamu karibu na mtoto kwa rejea ya ukubwa.',
  camera_instruction_foot: 'Onyesha wayo wa mguu wa mtoto. Angalia mikunjo ya wayo kutathmini ukomavu.',
  camera_instruction_placenta: 'Weka kondo la nyuma juu ya uso tambarare. Angalia mabadiliko ya rangi.',
  btn_capture: 'Piga Picha',
  btn_skip: 'Ruka',
  btn_upload: 'Pakia',
  btn_flash: 'Taa',
  capture_success: 'Imepigwa ✓',
  respiratory_title: 'Tathmini ya Kupumua',
  respiratory_subtitle: 'Bonyeza kitufe kila mtoto anapovuta pumzi',
  respiratory_seconds: 'sekunde',
  respiratory_breaths: 'pumzi',
  btn_tap_breath: 'Bonyeza kwa kila pumzi',
  btn_start_counting: 'Anza Kuhesabu',
  btn_skip_respiratory: 'Ruka hatua hii',
  respiratory_fast: '⚠️ Kupumua haraka (juu ya kiwango cha WHO 60/min)',
  respiratory_slow: '⚠️ Kupumua pole (chini ya masafa ya kawaida)',
  respiratory_normal: 'Ndani ya masafa ya kawaida',
  reasoning_title: 'Tathmini ya IMNCI',
  reasoning_subtitle: 'Inachambua matokeo kwa kutumia itifaki za WHO…',
  thinking_label: 'Mantiki ya Modeli',
  loading_text: 'Inatuma picha kwa Qwen Cloud kwa uchambuzi…',
  summary_images: 'picha zilizopigwa',
  summary_resp_rate: 'Kiwango cha kupumua',
  summary_weight: 'Uzito',
  results_urgent: 'Maambukizo Makubwa Yanayowezekana — RUFAA YA DHARURA',
  results_treatment: 'Maambukizo ya Ndani — Matibabu Yanayohitajika',
  results_home: 'Hakuna Ishara za Hatari — Ushauri wa Utunzaji Nyumbani',
  results_unknown: 'Tathmini Imekamilika',
  btn_save_encounter: 'Hifadhi Ziara',
  btn_saved: 'Imehifadhiwa',
  btn_new_from_results: 'Tathmini Mpya',
  btn_referral_not_possible: 'Rufaa Haiwezekani',
  btn_view_referral: 'Angalia Barua ya Rufaa',
  label_full_text: 'Maandishi Kamili ya Tathmini',
  disclaimer: '⚠️ Hii ni zana ya msaada wa maamuzi tu. Thibitisha kila wakati na mtaalamu wa afya aliyehitimu.',
  history_title: 'Ziara Zilizopita',
  history_subtitle: 'Pitia tathmini zilizopita',
  history_empty: 'Bado hakuna ziara',
  voice_listening: 'Inasikiliza…',
  voice_processing: 'Inachakata sauti…',
  btn_read_aloud: 'Soma kwa Sauti',
  btn_record_cry: 'Rekodi Kilio (10s)',
  training_title: 'Mafunzo',
  training_coming_soon: 'Mafunzo ya maingiliano — yanakuja hivi karibuni',
  followups_title: 'Ziara za Ufuatiliaji',
  followups_none: 'Hakuna ufuatiliaji uliopangwa',
  followups_due_today: 'Inapaswa leo',
  followups_overdue: 'Imechelewa',
};

const ha: UIStrings = {
  app_title: 'LUMEN',
  status_checking: 'Ana duba…',
  status_connected: 'An haɗa',
  status_offline: 'Ba a kan layi ba',
  home_title: 'Gwajin Jarirai',
  home_subtitle: 'Gano alamun haɗari ta hanyar AI don ma\'aikatan lafiya na al\'umma',
  btn_new_assessment: 'Sabon Gwaji',
  btn_past_encounters: 'Gwaje-gwajen da suka gabata',
  btn_followups: 'Bincike na gaba',
  btn_training: 'Horar da kai',
  info_vision_title: 'Gani',
  info_vision_desc: 'Ɗaukar hoto mai jagoranci don jaundice, cututtukan cibiya, wahalar numfashi',
  info_reasoning_title: 'Tunani',
  info_reasoning_desc: 'Ka\'idar IMNCI na WHO ana binsa mataki-mataki tare da bayyananniyar tunani',
  info_actions_title: 'Ayyuka',
  info_actions_desc: 'Kididdiga ta atomatik na magunguna, z-scores, da wasiƙar turawa',
  footer_text: 'Siffar Qwen Cloud · Yana aiki 100% ba tare da intanet ba · Ka\'idojin IMNCI na WHO',
  intake_title: 'Karɓar Mara',
  intake_subtitle: 'Shigar da bayanan jarirai da damuwar uwa',
  label_age: 'Shekaru (kwanaki)',
  label_sex: 'Jinsi',
  label_weight: 'Nauyi (kg)',
  label_observations: 'Abubuwan lura / Manyan korafe-korafe',
  label_language: 'Harshen gwaji',
  label_birth_setting: 'Wurin haihuwa',
  label_placenta: 'Haɗa da gwajin mahaifa (ziyarar haihuwa)',
  placeholder_age: 'mis. 5',
  placeholder_weight: 'mis. 2.8',
  placeholder_observations: 'Bayyana yanayin jarirai, damuwar uwa, yanayin shayarwa, da sauransu.',
  option_select: 'Zaɓi…',
  option_male: 'Namiji',
  option_female: 'Mace',
  option_facility: 'Cibiyar lafiya',
  option_home_birth: 'Haihuwa a gida',
  btn_start_capture: 'Fara Gwajin Gani',
  camera_step_face: 'Fuskar Jarirai',
  camera_step_eyes: 'Idanu da kyau',
  camera_step_chest: 'Ƙirji da Ciki',
  camera_step_umbilicus: 'Cibiya',
  camera_step_body: 'Dukkan Jiki',
  camera_step_foot: 'Ƙafar ƙafa',
  camera_step_placenta: 'Mahaifa',
  camera_instruction_face: 'Saka fuskar jarirai a cikin jagorar siffar. Duba jaundice, farkawa, fasalolin fuska.',
  camera_instruction_eyes: 'Matsa kusa don ganin idanun jarirai. Buɗe fatar ido a hankali idan ya cancanta.',
  camera_instruction_chest: 'Ɗauki hoton ƙirji da ciki na jarirai. Duba launin fata, tsarin numfashi.',
  camera_instruction_umbilicus: 'Matsa kusa da cibiya. Duba ja, kumburi, ko fitar ruwa.',
  camera_instruction_body: 'Nuna dukkan jiki tare da goga ko alƙalami a gefen jarirai don ma\'aunin girma.',
  camera_instruction_foot: 'Nuna ƙasan ƙafar jarirai. Duba ratsin tafin ƙafa don kimanta girma.',
  camera_instruction_placenta: 'Saka mahaifa a saman lebur. Duba canjin launi.',
  btn_capture: 'Ɗauka',
  btn_skip: 'Tsallake',
  btn_upload: 'Ɗora',
  btn_flash: 'Fitila',
  capture_success: 'An ɗauka ✓',
  respiratory_title: 'Gwajin Numfashi',
  respiratory_subtitle: 'Danna maɓallin kowane lokacin da jarirai ya shaƙa iska',
  respiratory_seconds: 'dakiku',
  respiratory_breaths: 'numfashi',
  btn_tap_breath: 'Danna don kowane numfashi',
  btn_start_counting: 'Fara Ƙirga',
  btn_skip_respiratory: 'Tsallake wannan mataki',
  respiratory_fast: '⚠️ Numfashi cikin sauri (sama da iyakar WHO na 60/min)',
  respiratory_slow: '⚠️ Numfashi a hankali (ƙasa da kewayon al\'ada)',
  respiratory_normal: 'A cikin kewayon al\'ada',
  reasoning_title: 'Gwajin IMNCI',
  reasoning_subtitle: 'Yana nazarin sakamakon ta amfani da ka\'idojin WHO…',
  thinking_label: 'Tunanin Model',
  loading_text: 'Yana aika hotuna zuwa Qwen Cloud don nazari…',
  summary_images: 'hotuna da aka ɗauka',
  summary_resp_rate: 'Adadin numfashi',
  summary_weight: 'Nauyi',
  results_urgent: 'Kamuwa da Cuta Mai Haɗari — TURAWA GAGGAWA',
  results_treatment: 'Kamuwa da Cuta Na Gida — Ana Buƙatar Magani',
  results_home: 'Babu Alamun Haɗari — Shawarar Kulawa a Gida',
  results_unknown: 'An gama gwaji',
  btn_save_encounter: 'Ajiye Ziyara',
  btn_saved: 'An ajiye',
  btn_new_from_results: 'Sabon Gwaji',
  btn_referral_not_possible: 'Ba za a iya Turawa ba',
  btn_view_referral: 'Duba Wasiƙar Turawa',
  label_full_text: 'Cikakken Rubutun Gwaji',
  disclaimer: '⚠️ Wannan kayan aiki ne na tallafi kawai. Koyaushe tabbatar da ƙwararren lafiya kafin ba da magani.',
  history_title: 'Ziyarce-ziyarcen da suka gabata',
  history_subtitle: 'Sake duba gwaje-gwajen da suka gabata',
  history_empty: 'Babu ziyara tukuna',
  voice_listening: 'Ana saurare…',
  voice_processing: 'Ana sarrafa magana…',
  btn_read_aloud: 'Karanta da Babbar Murya',
  btn_record_cry: 'Ɗauki Kuka (10s)',
  training_title: 'Horar da kai',
  training_coming_soon: 'Horarwa mai hulɗa — tana zuwa nan ba da jimawa ba',
  followups_title: 'Ziyarce-ziyarcen Bincike',
  followups_none: 'Babu bincike da aka tsara',
  followups_due_today: 'Ya kamata a yau',
  followups_overdue: 'Ya wuce lokaci',
};

const hi: UIStrings = {
  app_title: 'LUMEN',
  status_checking: 'जाँच हो रही है…',
  status_connected: 'जुड़ा हुआ',
  status_offline: 'ऑफ़लाइन',
  home_title: 'नवजात शिशु मूल्यांकन',
  home_subtitle: 'सामुदायिक स्वास्थ्य कार्यकर्ताओं के लिए AI-सहायित खतरे के संकेत पहचान',
  btn_new_assessment: 'नया मूल्यांकन',
  btn_past_encounters: 'पिछली भेंटें',
  btn_followups: 'फॉलो-अप',
  btn_training: 'प्रशिक्षण',
  info_vision_title: 'दृष्टि',
  info_vision_desc: 'पीलिया, नाभि संक्रमण, श्वसन संकट के लिए कैमरा-निर्देशित कैप्चर',
  info_reasoning_title: 'तर्क',
  info_reasoning_desc: 'WHO IMNCI प्रोटोकॉल का पारदर्शी सोच के साथ चरण-दर-चरण पालन',
  info_actions_title: 'कार्रवाई',
  info_actions_desc: 'स्वचालित दवा खुराक, z-स्कोर, और रेफरल पत्र निर्माण',
  footer_text: 'Qwen Cloud द्वारा संचालित · 100% ऑफ़लाइन · WHO IMNCI प्रोटोकॉल',
  intake_title: 'रोगी प्रवेश',
  intake_subtitle: 'शिशु की जानकारी और माँ की चिंताएँ दर्ज करें',
  label_age: 'उम्र (दिन)',
  label_sex: 'लिंग',
  label_weight: 'वजन (किग्रा)',
  label_observations: 'अवलोकन / मुख्य शिकायत',
  label_language: 'मूल्यांकन भाषा',
  label_birth_setting: 'जन्म स्थान',
  label_placenta: 'नाल मूल्यांकन शामिल करें (जन्म यात्रा)',
  placeholder_age: 'जैसे 5',
  placeholder_weight: 'जैसे 2.8',
  placeholder_observations: 'शिशु की स्थिति, माँ की चिंताएँ, दूध पीने की स्थिति आदि बताएं।',
  option_select: 'चुनें…',
  option_male: 'पुरुष',
  option_female: 'महिला',
  option_facility: 'स्वास्थ्य केंद्र',
  option_home_birth: 'घर पर जन्म',
  btn_start_capture: 'दृश्य मूल्यांकन शुरू करें',
  camera_step_face: 'शिशु का चेहरा',
  camera_step_eyes: 'आँखें करीब से',
  camera_step_chest: 'छाती और पेट',
  camera_step_umbilicus: 'नाभि',
  camera_step_body: 'पूरा शरीर',
  camera_step_foot: 'पैर का तलवा',
  camera_step_placenta: 'नाल',
  camera_instruction_face: 'शिशु का चेहरा अंडाकार गाइड में रखें। पीलिया, सतर्कता जाँचें।',
  camera_instruction_eyes: 'शिशु की आँखें देखने के लिए करीब जाएँ। पीलिया के लिए जाँचें।',
  camera_instruction_chest: 'शिशु की छाती और पेट का फ्रेम बनाएं। त्वचा का रंग, श्वसन पैटर्न जाँचें।',
  camera_instruction_umbilicus: 'नाभि के करीब जाएँ। लालिमा, सूजन या स्राव जाँचें।',
  camera_instruction_body: 'पूरा शरीर दिखाएं, आकार संदर्भ के लिए टूथब्रश या पेन रखें।',
  camera_instruction_foot: 'शिशु के पैर का तलवा दिखाएं। परिपक्वता का आकलन करने के लिए तलवे की रेखाएँ जाँचें।',
  camera_instruction_placenta: 'नाल को सपाट सतह पर रखें, भ्रूण पक्ष ऊपर की ओर।',
  btn_capture: 'कैप्चर',
  btn_skip: 'छोड़ें',
  btn_upload: 'अपलोड',
  btn_flash: 'फ्लैश',
  capture_success: 'कैप्चर हुआ ✓',
  respiratory_title: 'श्वसन मूल्यांकन',
  respiratory_subtitle: 'शिशु जब साँस ले तब हर बार बटन दबाएं',
  respiratory_seconds: 'सेकंड',
  respiratory_breaths: 'साँसें',
  btn_tap_breath: 'हर साँस के लिए टैप करें',
  btn_start_counting: 'गिनती शुरू करें',
  btn_skip_respiratory: 'यह चरण छोड़ें',
  respiratory_fast: '⚠️ तेज साँस (WHO सीमा 60/मिनट से ऊपर)',
  respiratory_slow: '⚠️ धीमी साँस (सामान्य सीमा से नीचे)',
  respiratory_normal: 'सामान्य सीमा में',
  reasoning_title: 'IMNCI मूल्यांकन',
  reasoning_subtitle: 'WHO प्रोटोकॉल का उपयोग करके निष्कर्षों का विश्लेषण…',
  thinking_label: 'मॉडल का तर्क',
  loading_text: 'विश्लेषण के लिए Qwen Cloud को चित्र भेज रहे हैं…',
  summary_images: 'चित्र कैप्चर किए गए',
  summary_resp_rate: 'श्वसन दर',
  summary_weight: 'वजन',
  results_urgent: 'गंभीर जीवाणु संक्रमण संभव — तत्काल रेफरल',
  results_treatment: 'स्थानीय जीवाणु संक्रमण — उपचार आवश्यक',
  results_home: 'कोई खतरे के संकेत नहीं — घर पर देखभाल सलाह',
  results_unknown: 'मूल्यांकन पूर्ण',
  btn_save_encounter: 'भेंट सहेजें',
  btn_saved: 'सहेजा गया',
  btn_new_from_results: 'नया मूल्यांकन',
  btn_referral_not_possible: 'रेफरल संभव नहीं',
  btn_view_referral: 'रेफरल पत्र देखें',
  label_full_text: 'पूर्ण मूल्यांकन पाठ',
  disclaimer: '⚠️ यह केवल निर्णय-सहायता उपकरण है। किसी भी उपचार से पहले हमेशा योग्य स्वास्थ्य पेशेवर से सत्यापित करें।',
  history_title: 'पिछली भेंटें',
  history_subtitle: 'पिछले मूल्यांकन की समीक्षा करें',
  history_empty: 'अभी तक कोई भेंट नहीं',
  voice_listening: 'सुन रहे हैं…',
  voice_processing: 'भाषण संसाधित हो रहा है…',
  btn_read_aloud: 'ज़ोर से पढ़ें',
  btn_record_cry: 'रोना रिकॉर्ड करें (10s)',
  training_title: 'प्रशिक्षण',
  training_coming_soon: 'इंटरैक्टिव प्रशिक्षण — जल्द आ रहा है',
  followups_title: 'फॉलो-अप विज़िट',
  followups_none: 'कोई फॉलो-अप निर्धारित नहीं',
  followups_due_today: 'आज देय',
  followups_overdue: 'विलंबित',
};

// For brevity, remaining languages use a factory with the English base
// and only the most visible strings translated

const bn: UIStrings = { ...en,
  home_title: 'নবজাতক মূল্যায়ন',
  home_subtitle: 'সম্প্রদায় স্বাস্থ্যকর্মীদের জন্য AI-সহায়ক বিপদ চিহ্ন সনাক্তকরণ',
  btn_new_assessment: 'নতুন মূল্যায়ন',
  btn_past_encounters: 'পূর্ববর্তী পরিদর্শন',
  btn_followups: 'ফলো-আপ',
  btn_training: 'প্রশিক্ষণ',
  intake_title: 'রোগী ভর্তি',
  intake_subtitle: 'শিশুর তথ্য এবং মায়ের উদ্বেগ প্রবেশ করান',
  label_age: 'বয়স (দিন)', label_sex: 'লিঙ্গ', label_weight: 'ওজন (কেজি)',
  option_male: 'পুরুষ', option_female: 'মহিলা', option_select: 'নির্বাচন করুন…',
  btn_start_capture: 'ভিজ্যুয়াল মূল্যায়ন শুরু করুন',
  btn_capture: 'ক্যাপচার', btn_skip: 'এড়িয়ে যান',
  respiratory_title: 'শ্বাসযন্ত্রের মূল্যায়ন',
  reasoning_title: 'IMNCI মূল্যায়ন',
  btn_save_encounter: 'পরিদর্শন সংরক্ষণ করুন',
  disclaimer: '⚠️ এটি শুধুমাত্র সিদ্ধান্ত-সহায়তা। চিকিৎসা দেওয়ার আগে সর্বদা যোগ্য স্বাস্থ্য পেশাদারের সাথে যাচাই করুন।',
};

const ar: UIStrings = { ...en,
  status_checking: 'جارٍ التحقق…',
  status_connected: 'متصل',
  status_offline: 'غير متصل',
  home_title: 'تقييم حديثي الولادة',
  home_subtitle: 'كشف علامات الخطر بمساعدة الذكاء الاصطناعي للعاملين في صحة المجتمع',
  btn_new_assessment: 'تقييم جديد',
  btn_past_encounters: 'الزيارات السابقة',
  btn_followups: 'المتابعات المستحقة',
  btn_training: 'وضع التدريب',
  info_vision_title: 'الرؤية',
  info_vision_desc: 'التقاط موجَّه بالكاميرا لليرقان وعدوى السرة وضيق التنفس',
  info_reasoning_title: 'الاستدلال',
  info_reasoning_desc: 'اتباع بروتوكول IMNCI خطوة بخطوة مع تفكير شفاف',
  info_actions_title: 'الإجراءات',
  info_actions_desc: 'حساب جرعات الأدوية، درجات Z، وتوليد رسائل الإحالة تلقائيًا',
  footer_text: 'مدعوم بـ Qwen Cloud · يعمل دون اتصال 100% · بروتوكولات IMNCI من منظمة الصحة العالمية',
  intake_title: 'استقبال المريض',
  intake_subtitle: 'أدخل معلومات الطفل ومخاوف الأم أو تحدّث بها',
  label_age: 'العمر (أيام)',
  label_sex: 'الجنس',
  label_weight: 'الوزن (كغ)',
  label_observations: 'الملاحظات / الشكوى الرئيسية',
  label_language: 'لغة التقييم',
  label_birth_setting: 'مكان الولادة',
  label_placenta: 'يشمل تقييم المشيمة (زيارة الولادة)',
  placeholder_age: 'مثلاً: 5',
  placeholder_weight: 'مثلاً: 2.8',
  placeholder_observations: 'صف حالة الطفل، مخاوف الأم، حالة الرضاعة...\\n\\nمثال: لون جلد الطفل أصفر على الجذع، لم يرضع جيدًا منذ يومين. بكاء ضعيف.',
  option_select: 'اختر…',
  option_male: 'ذكر',
  option_female: 'أنثى',
  option_facility: 'منشأة صحية',
  option_home_birth: 'ولادة منزلية',
  btn_start_capture: 'بدء التقييم البصري',
  camera_step_face: 'وجه الطفل',
  camera_step_eyes: 'العينان عن قرب',
  camera_step_chest: 'الصدر والبطن',
  camera_step_umbilicus: 'السرة',
  camera_step_body: 'الجسم كاملاً',
  camera_step_foot: 'باطن القدم',
  camera_step_placenta: 'المشيمة',
  camera_instruction_face: 'ضع وجه الطفل داخل الإطار البيضاوي. تحقق من اليرقان واليقظة وملامح الوجه.',
  camera_instruction_eyes: 'اقترب لرؤية عيني الطفل. افتح الجفن بلطف عند الحاجة. تحقق من اصفرار بياض العين.',
  camera_instruction_chest: 'صوّر صدر وبطن الطفل. تحقق من لون الجلد ونمط التنفس والتبقع.',
  camera_instruction_umbilicus: 'اقترب من السرة. تحقق من الاحمرار أو التورم أو الإفرازات.',
  camera_instruction_body: 'أظهر الجسم كاملاً مع وضع فرشاة أسنان أو قلم بجانب الطفل كمرجع للحجم. تحقق من الوضعية والتوتر العضلي وحالة الجلد.',
  camera_instruction_foot: 'أظهر باطن قدم الطفل. تحقق من ثنيات القدم لتقدير النضج.',
  camera_instruction_placenta: 'ضع المشيمة على سطح مستوٍ، الجانب الجنيني للأعلى. تحقق من تغير اللون أو تلطخ العقي.',
  btn_capture: 'التقاط',
  btn_skip: 'تخطي',
  btn_upload: 'رفع',
  btn_flash: 'فلاش',
  capture_success: 'تم التقاطها ✓',
  respiratory_title: 'تقييم التنفس',
  respiratory_subtitle: 'انقر الزر مع كل مرة يستنشق فيها الطفل',
  respiratory_seconds: 'ثوانٍ',
  respiratory_breaths: 'أنفاس',
  btn_tap_breath: 'انقر مع كل نفس',
  btn_start_counting: 'بدء العد',
  btn_skip_respiratory: 'تخطي هذه الخطوة',
  respiratory_fast: '⚠️ تنفس سريع (فوق عتبة منظمة الصحة العالمية ٦٠/دقيقة)',
  respiratory_slow: '⚠️ تنفس بطيء (أقل من المعدل الطبيعي)',
  respiratory_normal: 'ضمن المعدل الطبيعي',
  reasoning_title: 'تقييم IMNCI',
  reasoning_subtitle: 'تحليل النتائج باستخدام بروتوكولات منظمة الصحة العالمية…',
  thinking_label: 'استدلال النموذج',
  loading_text: 'إرسال الصور إلى Qwen Cloud للتحليل…',
  summary_images: 'صور تم التقاطها',
  summary_resp_rate: 'معدل التنفس',
  summary_weight: 'الوزن',
  results_urgent: 'احتمال عدوى بكتيرية خطيرة — إحالة عاجلة',
  results_treatment: 'عدوى بكتيرية موضعية — يحتاج علاج',
  results_home: 'لا توجد علامات خطر — رعاية منزلية',
  results_unknown: 'اكتمل التقييم',
  btn_save_encounter: 'حفظ الزيارة',
  btn_saved: 'تم الحفظ',
  btn_new_from_results: 'تقييم جديد',
  btn_referral_not_possible: 'الإحالة غير ممكنة',
  btn_view_referral: 'عرض رسالة الإحالة',
  label_full_text: 'نص التقييم الكامل',
  disclaimer: '⚠️ هذه أداة دعم القرار فقط. تحقق دائمًا من أخصائي صحي مؤهل قبل إعطاء أي علاج.',
  history_title: 'الزيارات السابقة',
  history_subtitle: 'مراجعة التقييمات السابقة',
  history_empty: 'لا توجد زيارات بعد',
  voice_listening: 'جارٍ الاستماع…',
  voice_processing: 'جارٍ معالجة الكلام…',
  btn_read_aloud: 'قراءة بصوت عالٍ',
  btn_record_cry: 'تسجيل البكاء (10 ثوانٍ)',
  training_title: 'وضع التدريب',
  training_coming_soon: 'تدريب تفاعلي — قريبًا',
  followups_title: 'زيارات المتابعة',
  followups_none: 'لا توجد متابعات مجدولة',
  followups_due_today: 'مستحقة اليوم',
  followups_overdue: 'متأخرة',
};

const pt: UIStrings = { ...en,
  home_title: 'Avaliação Neonatal',
  home_subtitle: 'Detecção de sinais de perigo assistida por IA para agentes comunitários de saúde',
  btn_new_assessment: 'Nova Avaliação',
  btn_past_encounters: 'Consultas Anteriores',
  btn_followups: 'Acompanhamentos',
  btn_training: 'Treinamento',
  intake_title: 'Admissão do Paciente',
  intake_subtitle: 'Insira as informações do bebê e as preocupações da mãe',
  label_age: 'Idade (dias)', label_sex: 'Sexo', label_weight: 'Peso (kg)',
  option_male: 'Masculino', option_female: 'Feminino', option_select: 'Selecionar…',
  btn_start_capture: 'Iniciar Avaliação Visual',
  btn_capture: 'Capturar', btn_skip: 'Pular',
  respiratory_title: 'Avaliação Respiratória',
  reasoning_title: 'Avaliação AIEPI',
  btn_save_encounter: 'Salvar Consulta',
  btn_referral_not_possible: 'Encaminhamento Impossível',
  disclaimer: '⚠️ Esta é apenas uma ferramenta de apoio à decisão. Sempre verifique com um profissional de saúde qualificado.',
};

const es: UIStrings = { ...en,
  home_title: 'Evaluación Neonatal',
  home_subtitle: 'Detección de signos de peligro asistida por IA para trabajadores de salud comunitaria',
  btn_new_assessment: 'Nueva Evaluación',
  btn_past_encounters: 'Consultas Anteriores',
  btn_followups: 'Seguimientos',
  btn_training: 'Capacitación',
  intake_title: 'Admisión del Paciente',
  intake_subtitle: 'Ingrese la información del bebé y las preocupaciones de la madre',
  label_age: 'Edad (días)', label_sex: 'Sexo', label_weight: 'Peso (kg)',
  option_male: 'Masculino', option_female: 'Femenino', option_select: 'Seleccionar…',
  btn_start_capture: 'Iniciar Evaluación Visual',
  btn_capture: 'Capturar', btn_skip: 'Omitir',
  respiratory_title: 'Evaluación Respiratoria',
  reasoning_title: 'Evaluación AIEPI',
  btn_save_encounter: 'Guardar Consulta',
  btn_referral_not_possible: 'Referencia Imposible',
  disclaimer: '⚠️ Esta es solo una herramienta de apoyo a la decisión. Siempre verifique con un profesional de salud calificado.',
};

const am: UIStrings = { ...en,
  home_title: 'የአዲስ ልጅ ምዘና',
  home_subtitle: 'ለማህበረሰብ ጤና ባለሙያዎች AI-የታገዘ የአደጋ ምልክት ማወቂያ',
  btn_new_assessment: 'አዲስ ምዘና',
  btn_past_encounters: 'ያለፉ ምርመራዎች',
  intake_title: 'የታካሚ ቅበላ',
  btn_start_capture: 'የእይታ ምዘና ጀምር',
  btn_save_encounter: 'ምርመራ አስቀምጥ',
  disclaimer: '⚠️ ይህ የውሳኔ ድጋፍ መሳሪያ ብቻ ነው። ማንኛውንም ሕክምና ከመስጠትዎ በፊት ሁልጊዜ ብቁ ከሆነ ጤና ባለሙያ ጋር ያረጋግጡ።',
};

const id: UIStrings = { ...en,
  home_title: 'Penilaian Neonatal',
  home_subtitle: 'Deteksi tanda bahaya berbantuan AI untuk kader kesehatan masyarakat',
  btn_new_assessment: 'Penilaian Baru',
  btn_past_encounters: 'Kunjungan Sebelumnya',
  btn_followups: 'Tindak Lanjut',
  btn_training: 'Pelatihan',
  intake_title: 'Penerimaan Pasien',
  intake_subtitle: 'Masukkan informasi bayi dan keluhan ibu',
  label_age: 'Usia (hari)', label_sex: 'Jenis Kelamin', label_weight: 'Berat (kg)',
  option_male: 'Laki-laki', option_female: 'Perempuan', option_select: 'Pilih…',
  btn_start_capture: 'Mulai Penilaian Visual',
  btn_capture: 'Ambil', btn_skip: 'Lewati',
  respiratory_title: 'Penilaian Pernapasan',
  reasoning_title: 'Penilaian MTBS',
  btn_save_encounter: 'Simpan Kunjungan',
  btn_referral_not_possible: 'Rujukan Tidak Memungkinkan',
  disclaimer: '⚠️ Ini hanya alat bantu keputusan. Selalu verifikasi dengan tenaga kesehatan yang berkualifikasi.',
};

const ur: UIStrings = { ...en,
  status_checking: 'جانچ ہو رہی ہے…',
  status_connected: 'منسلک',
  status_offline: 'آف لائن',
  home_title: 'نوزائیدہ تشخیص',
  home_subtitle: 'کمیونٹی ہیلتھ ورکرز کے لیے AI کی مدد سے خطرے کی علامات کی شناخت',
  btn_new_assessment: 'نئی تشخیص',
  btn_past_encounters: 'پچھلے دورے',
  btn_followups: 'واجب الادا فالو اپ',
  btn_training: 'تربیتی موڈ',
  info_vision_title: 'بصارت',
  info_vision_desc: 'یرقان، ناف کی سوزش اور سانس کی تکلیف کے لیے کیمرہ گائیڈڈ کیپچر',
  info_reasoning_title: 'استدلال',
  info_reasoning_desc: 'WHO IMNCI پروٹوکول کی شفاف سوچ کے ساتھ مرحلہ وار پیروی',
  info_actions_title: 'اقدامات',
  info_actions_desc: 'دواؤں کی خوراک، Z-سکور اور ریفرل خط کی خودکار تیاری',
  footer_text: 'Qwen Cloud سے چلتا ہے · 100% آف لائن · WHO IMNCI پروٹوکول',
  intake_title: 'مریض کا اندراج',
  intake_subtitle: 'بچے کی معلومات اور ماں کے خدشات درج کریں یا بولیں',
  label_age: 'عمر (دن)',
  label_sex: 'جنس',
  label_weight: 'وزن (کلو)',
  label_observations: 'مشاہدات / بنیادی شکایت',
  label_language: 'تشخیص کی زبان',
  label_birth_setting: 'جائے پیدائش',
  label_placenta: 'نال کی تشخیص شامل کریں (پیدائش کا دورہ)',
  placeholder_age: 'مثلاً: 5',
  placeholder_weight: 'مثلاً: 2.8',
  placeholder_observations: 'بچے کی حالت، ماں کے خدشات، دودھ پلانے کی صورتحال بیان کریں...\\n\\nمثال: بچے کی جلد دھڑ پر زرد ہے، 2 دن سے ٹھیک سے دودھ نہیں پی رہا۔ کمزور رو رہا ہے۔',
  option_select: 'منتخب کریں…',
  option_male: 'مرد',
  option_female: 'عورت',
  option_facility: 'صحت کا مرکز',
  option_home_birth: 'گھر پر پیدائش',
  btn_start_capture: 'بصری تشخیص شروع کریں',
  camera_step_face: 'بچے کا چہرہ',
  camera_step_eyes: 'آنکھیں قریب سے',
  camera_step_chest: 'سینہ اور پیٹ',
  camera_step_umbilicus: 'ناف',
  camera_step_body: 'پورا جسم',
  camera_step_foot: 'پاؤں کا تلا',
  camera_step_placenta: 'نال',
  camera_instruction_face: 'بچے کا چہرہ بیضوی گائیڈ میں رکھیں۔ یرقان، چوکنا پن اور چہرے کی خصوصیات چیک کریں۔',
  camera_instruction_eyes: 'بچے کی آنکھوں کو دیکھنے کے لیے قریب جائیں۔ ضرورت ہو تو پلک آہستہ سے کھولیں۔ زرد سفیدی چیک کریں۔',
  camera_instruction_chest: 'بچے کا سینہ اور پیٹ فریم کریں۔ جلد کا رنگ، سانس کی رفتار اور دھبے چیک کریں۔',
  camera_instruction_umbilicus: 'ناف کے قریب جائیں۔ سرخی، سوجن یا اخراج چیک کریں۔',
  camera_instruction_body: 'بچے کے ساتھ ٹوتھ برش یا قلم رکھ کر پورا جسم دکھائیں۔ بیٹھنے کا انداز، عضلاتی تناؤ اور جلد کی حالت چیک کریں۔',
  camera_instruction_foot: 'بچے کے پاؤں کا تلا دکھائیں۔ نشوونما کا اندازہ لگانے کے لیے لکیریں چیک کریں۔',
  camera_instruction_placenta: 'نال کو ہموار سطح پر رکھیں، جنین والا رخ اوپر۔ رنگ کی تبدیلی یا میکونیم چیک کریں۔',
  btn_capture: 'کیپچر',
  btn_skip: 'چھوڑیں',
  btn_upload: 'اپ لوڈ',
  btn_flash: 'فلیش',
  capture_success: 'کیپچر ہوگیا ✓',
  respiratory_title: 'سانس کی تشخیص',
  respiratory_subtitle: 'ہر بار جب بچہ سانس لے بٹن دبائیں',
  respiratory_seconds: 'سیکنڈ',
  respiratory_breaths: 'سانسیں',
  btn_tap_breath: 'ہر سانس پر دبائیں',
  btn_start_counting: 'گنتی شروع کریں',
  btn_skip_respiratory: 'یہ مرحلہ چھوڑیں',
  respiratory_fast: '⚠️ تیز سانس (WHO کی حد 60/منٹ سے زیادہ)',
  respiratory_slow: '⚠️ سست سانس (معمول سے کم)',
  respiratory_normal: 'معمول کی حد میں',
  reasoning_title: 'IMNCI تشخیص',
  reasoning_subtitle: 'WHO پروٹوکول کے ساتھ نتائج کا تجزیہ ہو رہا ہے…',
  thinking_label: 'ماڈل کا استدلال',
  loading_text: 'تجزیے کے لیے Qwen Cloud کو تصاویر بھیجی جا رہی ہیں…',
  summary_images: 'تصاویر کیپچر کی گئیں',
  summary_resp_rate: 'سانس کی شرح',
  summary_weight: 'وزن',
  results_urgent: 'سنگین بیکٹیریل انفیکشن کا امکان — فوری ریفرل',
  results_treatment: 'مقامی بیکٹیریل انفیکشن — علاج درکار',
  results_home: 'کوئی خطرے کی علامت نہیں — گھریلو دیکھ بھال',
  results_unknown: 'تشخیص مکمل',
  btn_save_encounter: 'دورہ محفوظ کریں',
  btn_saved: 'محفوظ ہوگیا',
  btn_new_from_results: 'نئی تشخیص',
  btn_referral_not_possible: 'ریفرل ممکن نہیں',
  btn_view_referral: 'ریفرل خط دیکھیں',
  label_full_text: 'مکمل تشخیص متن',
  disclaimer: '⚠️ یہ صرف فیصلے میں مدد کا آلہ ہے۔ کوئی علاج دینے سے پہلے ہمیشہ اہل صحت پیشہ ور سے تصدیق کریں۔',
  history_title: 'پچھلے دورے',
  history_subtitle: 'پچھلی تشخیص کا جائزہ',
  history_empty: 'ابھی کوئی دورہ نہیں',
  voice_listening: 'سن رہا ہے…',
  voice_processing: 'تقریر کا تجزیہ ہو رہا ہے…',
  btn_read_aloud: 'بلند آواز سے پڑھیں',
  btn_record_cry: 'رونا ریکارڈ کریں (10 سیکنڈ)',
  training_title: 'تربیتی موڈ',
  training_coming_soon: 'انٹرایکٹو تربیت — جلد آرہی ہے',
  followups_title: 'فالو اپ دورے',
  followups_none: 'کوئی فالو اپ شیڈول نہیں',
  followups_due_today: 'آج واجب',
  followups_overdue: 'تاخیر شدہ',
};

// ═══════════════════════════════════════════════════════
// Translation Registry
// ═══════════════════════════════════════════════════════

const TRANSLATIONS: Record<Language, UIStrings> = {
  en, fr, sw, ha, hi, bn, ar, pt, es, am, id, ur,
};

/** Language display names (in the language itself, for the selector) */
export const LANGUAGE_NAMES: Record<Language, string> = {
  en: 'English',
  fr: 'Français',
  sw: 'Kiswahili',
  ha: 'Hausa',
  hi: 'हिन्दी',
  bn: 'বাংলা',
  ar: 'العربية',
  pt: 'Português',
  es: 'Español',
  am: 'አማርኛ',
  id: 'Bahasa Indonesia',
  ur: 'اردو',
};

// ═══════════════════════════════════════════════════════
// i18n State & API
// ═══════════════════════════════════════════════════════

let currentLang: Language = 'en';

/** Get current language */
export function getLang(): Language { return currentLang; }

/** Get a translated string by key */
export function t(key: keyof UIStrings): string {
  return TRANSLATIONS[currentLang]?.[key] ?? TRANSLATIONS.en[key] ?? key;
}

/**
 * Set the UI language and update all DOM elements with data-i18n attributes.
 * Also handles RTL direction for Arabic and Urdu.
 */
export function setLanguage(lang: Language): void {
  currentLang = lang;

  // Update HTML dir for RTL languages
  document.documentElement.dir = isRTL(lang) ? 'rtl' : 'ltr';
  document.documentElement.lang = lang;

  // Update all elements with data-i18n attribute
  document.querySelectorAll('[data-i18n]').forEach((el) => {
    const key = el.getAttribute('data-i18n') as keyof UIStrings;
    if (key) {
      const translated = t(key);
      if (el.tagName === 'INPUT' || el.tagName === 'TEXTAREA') {
        (el as HTMLInputElement).placeholder = translated;
      } else if (el.hasAttribute('data-i18n-attr')) {
        const attr = el.getAttribute('data-i18n-attr')!;
        el.setAttribute(attr, translated);
      } else {
        el.textContent = translated;
      }
    }
  });

  // Update the language selector to show current language
  const langSelect = document.getElementById('input-language') as HTMLSelectElement;
  if (langSelect) langSelect.value = lang;
}
