// CREDIT CARD TRANSACTION ANOMALY ONTOLOGY
// Derived from: cc_txn_monitor_anomalies.txt

// -------------------------------------------------------------------
// CONSTRAINTS / INDEXES
// -------------------------------------------------------------------
CREATE CONSTRAINT anomaly_category_name IF NOT EXISTS
FOR (c:AnomalyCategory) REQUIRE c.name IS UNIQUE;

CREATE CONSTRAINT anomaly_pattern_name IF NOT EXISTS
FOR (p:AnomalyPattern) REQUIRE p.name IS UNIQUE;

CREATE CONSTRAINT detection_rule_name IF NOT EXISTS
FOR (r:DetectionRule) REQUIRE r.name IS UNIQUE;

CREATE CONSTRAINT action_name IF NOT EXISTS
FOR (a:Action) REQUIRE a.name IS UNIQUE;

CREATE CONSTRAINT data_element_name IF NOT EXISTS
FOR (d:DataElement) REQUIRE d.name IS UNIQUE;

CREATE CONSTRAINT metric_name IF NOT EXISTS
FOR (m:Metric) REQUIRE m.name IS UNIQUE;

CREATE CONSTRAINT business_rule_name IF NOT EXISTS
FOR (b:BusinessRule) REQUIRE b.name IS UNIQUE;

CREATE CONSTRAINT risk_model_name IF NOT EXISTS
FOR (rm:RiskModel) REQUIRE rm.name IS UNIQUE;

// -------------------------------------------------------------------
// DOMAIN + GLOBAL RISK MODEL
// -------------------------------------------------------------------
MERGE (dom:Domain {name: "Credit Card Transaction Monitoring"})
  ON CREATE SET dom.description = "Ontology for AI-based credit card transaction monitoring, anomalies and fraud risk.";

MERGE (rm:RiskModel {name: "Composite Anomaly Risk Score"})
  ON CREATE SET rm.description = "Weighted risk scoring based on combination of anomaly patterns.",
                rm.method = "Weighted sum of anomaly flags and severity, with thresholds for alerts and blocking.";

MERGE (dom)-[:USES_RISK_MODEL]->(rm);

// ===================================================================
// DATA ELEMENTS (DIMENSIONS / SIGNALS)
// ===================================================================
UNWIND [
  {
    name: "transaction_amount",
    type: "numeric",
    description: "Monetary amount of a single transaction."
  },
  {
    name: "user_mean_amount",
    type: "numeric",
    description: "Historical mean transaction amount for the user."
  },
  {
    name: "user_amount_std_dev",
    type: "numeric",
    description: "Standard deviation of transaction amounts for the user."
  },
  {
    name: "transaction_timestamp",
    type: "datetime",
    description: "Timestamp when the transaction occurred."
  },
  {
    name: "merchant_id",
    type: "string",
    description: "Identifier of the merchant."
  },
  {
    name: "merchant_category_code",
    type: "string",
    description: "Standard merchant category code (MCC)."
  },
  {
    name: "transaction_status",
    type: "string",
    description: "Status such as APPROVED or DECLINED."
  },
  {
    name: "card_id",
    type: "string",
    description: "Identifier for the credit card / account."
  },
  {
    name: "user_id",
    type: "string",
    description: "Identifier of the cardholder."
  },
  {
    name: "geo_location",
    type: "string",
    description: "Geographical location of the transaction (e.g., lat/long, city, country)."
  },
  {
    name: "billing_zip",
    type: "string",
    description: "Billing ZIP/postal code of the cardholder."
  },
  {
    name: "ip_address",
    type: "string",
    description: "IP address associated with the transaction."
  },
  {
    name: "device_fingerprint",
    type: "string",
    description: "Device/browser/OS fingerprint of the user session."
  },
  {
    name: "auth_method",
    type: "string",
    description: "Authentication method used, e.g., 3DS, none."
  },
  {
    name: "referrer",
    type: "string",
    description: "HTTP referrer / origin site for CNP transactions."
  },
  {
    name: "decline_count_window",
    type: "numeric",
    description: "Number of declined transactions within a configurable time window."
  },
  {
    name: "txn_count_window",
    type: "numeric",
    description: "Number of transactions within a time window."
  },
  {
    name: "txn_sum_window",
    type: "numeric",
    description: "Total transaction amount within a time window."
  },
  {
    name: "distance_km",
    type: "numeric",
    description: "Geographical distance between sequential transactions."
  },
  {
    name: "user_time_profile",
    type: "vector",
    description: "Histogram of typical transaction hours for a user."
  },
  {
    name: "user_category_profile",
    type: "vector",
    description: "Distribution of typical merchant categories for a user."
  },
  {
    name: "network_risk_score",
    type: "numeric",
    description: "Risk score derived from IP / network metadata."
  },
  {
    name: "ip_reputation_score",
    type: "numeric",
    description: "Reputation signal for IP from external threat intelligence."
  },
  {
    name: "mcc_risk_score",
    type: "numeric",
    description: "Risk associated with a merchant category."
  },
  {
    name: "card_breach_flag",
    type: "boolean",
    description: "Indicator if card appears in known breach lists."
  },
  {
    name: "account_dormancy_days",
    type: "numeric",
    description: "Days since the last transaction on the account."
  },
  {
    name: "credit_limit",
    type: "numeric",
    description: "Available credit limit for the card."
  },
  {
    name: "outstanding_balance",
    type: "numeric",
    description: "Current outstanding balance on the card."
  },
  {
    name: "repayment_history_score",
    type: "numeric",
    description: "Score summarizing repayment timeliness."
  },
  {
    name: "typing_pattern_score",
    type: "numeric",
    description: "Behavioral biometric score for data entry patterns."
  }
] AS d
MERGE (de:DataElement {name: d.name})
  ON CREATE SET de.type = d.type,
                de.description = d.description;

MERGE (dom)-[:HAS_DATA_ELEMENT]->(de);

// ===================================================================
// STANDARD METRICS USED BY DETECTION RULES
// ===================================================================
UNWIND [
  {
    name: "amount_vs_user_baseline_zscore",
    description: "Z-score of transaction_amount relative to user_mean_amount and user_amount_std_dev.",
    formula: "z = (transaction_amount - user_mean_amount) / user_amount_std_dev"
  },
  {
    name: "txn_count_10min",
    description: "Transaction count in the last 10 minutes per card or user.",
    formula: "COUNT(txn WHERE timestamp in last 10 minutes)"
  },
  {
    name: "low_amount_txn_count_10min",
    description: "Count of low-value transactions (e.g., <= 1 USD) within 10 minutes.",
    formula: "COUNT(txn WHERE amount <= 1 AND timestamp in last 10 minutes)"
  },
  {
    name: "txn_velocity_per_hour",
    description: "Number of transactions per hour.",
    formula: "COUNT(txn)/1 hour"
  },
  {
    name: "decline_to_approve_ratio",
    description: "Ratio of declined to approved attempts in a short window.",
    formula: "declines / (approvals + 1)"
  },
  {
    name: "geo_travel_speed_kmph",
    description: "Derived speed between consecutive transactions.",
    formula: "distance_km / time_delta_hours"
  },
  {
    name: "merchant_entropy",
    description: "Entropy of merchant distribution for a user.",
    formula: "H = - Σ p(m) log p(m)"
  },
  {
    name: "category_distribution_divergence",
    description: "Divergence between current and historical spend categories.",
    formula: "e.g., KL-divergence between current and historical category distributions"
  },
  {
    name: "time_of_day_deviation_score",
    description: "Deviation of transaction hour from user's time profile.",
    formula: "Distance between transaction hour and typical active hours"
  }
] AS m
MERGE (metric:Metric {name: m.name})
  ON CREATE SET metric.description = m.description,
                metric.formula = m.formula;

MERGE (rm)-[:USES_METRIC]->(metric);

// Link metrics to data elements (simplified)
MATCH (m1:Metric {name: "amount_vs_user_baseline_zscore"}),
      (a:DataElement {name: "transaction_amount"}),
      (mu:DataElement {name: "user_mean_amount"}),
      (sd:DataElement {name: "user_amount_std_dev"})
MERGE (m1)-[:MEASURES]->(a)
MERGE (m1)-[:MEASURES]->(mu)
MERGE (m1)-[:MEASURES]->(sd);

MATCH (m2:Metric {name: "low_amount_txn_count_10min"}),
      (amt:DataElement {name: "transaction_amount"}),
      (ts:DataElement {name: "transaction_timestamp"})
MERGE (m2)-[:MEASURES]->(amt)
MERGE (m2)-[:MEASURES]->(ts);

// ===================================================================
// ACTIONS (WHAT THE SYSTEM DOES)
// ===================================================================
UNWIND [
  {
    name: "ALERT",
    severity: "medium",
    description: "Generate an alert for manual review by fraud operations."
  },
  {
    name: "BLOCK_TRANSACTION",
    severity: "high",
    description: "Decline/block the transaction in real-time."
  },
  {
    name: "CHALLENGE_AUTH",
    severity: "medium",
    description: "Trigger step-up authentication (e.g., 3DS, OTP)."
  },
  {
    name: "MONITOR",
    severity: "low",
    description: "Log anomaly and continue monitoring without immediate blocking."
  },
  {
    name: "LOCK_ACCOUNT",
    severity: "critical",
    description: "Lock the card/account after repeated malicious behavior."
  }
] AS a
MERGE (act:Action {name: a.name})
  ON CREATE SET act.severity = a.severity,
                act.description = a.description;

MERGE (dom)-[:HAS_ACTION]->(act);

// ===================================================================
// BUSINESS RULES & IMPLEMENTATION CONSIDERATIONS
// ===================================================================
UNWIND [
  {
    name: "CompositeRiskScoring",
    description: "Use composite risk scores from multiple anomaly signals instead of single-trigger blocks.",
    category: "Scoring"
  },
  {
    name: "RealTimeVelocityMonitoring",
    description: "Perform real-time checks for velocity/frequency anomalies.",
    category: "Monitoring"
  },
  {
    name: "BatchLongTermAnalysis",
    description: "Use batch analytics for long-term patterns like bust-out fraud.",
    category: "Monitoring"
  },
  {
    name: "FalsePositiveMitigation",
    description: "Use feedback loops, whitelisting, and user confirmations to reduce false positives.",
    category: "Quality"
  },
  {
    name: "ThreatModelUpdating",
    description: "Continuously update detection logic and models based on new fraud patterns.",
    category: "Governance"
  },
  {
    name: "DataPrivacyCompliance",
    description: "Align detection and data usage with privacy regulations (e.g., GDPR, PCI DSS).",
    category: "Compliance"
  }
] AS b
MERGE (br:BusinessRule {name: b.name})
  ON CREATE SET br.description = b.description,
                br.category = b.category;

MERGE (dom)-[:HAS_BUSINESS_RULE]->(br)
MERGE (rm)-[:GOVERNED_BY]->(br);

// ===================================================================
// TAXONOMY: ANOMALY CATEGORIES
// ===================================================================
UNWIND [
  {
    name: "Transaction Amount Anomalies",
    description: "Anomalies related to the monetary value of single transactions or sequences."
  },
  {
    name: "Frequency and Velocity Anomalies",
    description: "Anomalies based on the rate and volume of transactions over time."
  },
  {
    name: "Location-Based Anomalies",
    description: "Anomalies arising from geographical inconsistencies or suspicious locations."
  },
  {
    name: "Time-Based Anomalies",
    description: "Anomalies tied to the time-of-day, day-of-week, or seasonal behavior."
  },
  {
    name: "Merchant-Related Anomalies",
    description: "Anomalies associated with merchant type, history, or naming patterns."
  },
  {
    name: "Behavioral and User Profile Deviations",
    description: "Anomalies where the user's overall behavior deviates from normal profile."
  },
  {
    name: "Contextual and Network Anomalies",
    description: "Anomalies involving IP, device, network context and external intelligence."
  }
] AS c
MERGE (cat:AnomalyCategory {name: c.name})
  ON CREATE SET cat.description = c.description;

MERGE (dom)-[:HAS_CATEGORY]->(cat);

// ===================================================================
// ANOMALY PATTERNS, INSIGHTS, DETECTION LOGIC, ACTIONS
// ===================================================================

// 1. TRANSACTION AMOUNT ANOMALIES
MATCH (cat:AnomalyCategory {name: "Transaction Amount Anomalies"})
WITH cat

UNWIND [
  {
    name: "High-Value Transaction Spike",
    shortName: "High-Value Transactions",
    description: "Sudden large purchase exceeding user's typical spend.",
    whyMalicious: "Could indicate account takeover or use of stolen card.",
    example: "User average is 50 USD, new transaction is 5,000 USD.",
    ruleName: "Rule_HighValue_vs_UserBaseline",
    ruleLogic: "Flag when transaction_amount > user_mean_amount + 3 * user_amount_std_dev or significantly close to credit_limit.",
    defaultAction: "CHALLENGE_AUTH",
    severity: "high"
  },
  {
    name: "Micro-Transaction Card Testing",
    shortName: "Micro-Transactions (Card Testing)",
    description: "Multiple very low-value charges in quick succession.",
    whyMalicious: "Fraudsters test stolen card validity with tiny amounts.",
    example: "More than 5 transactions between 0.01–1.00 USD in 10 minutes.",
    ruleName: "Rule_MicroTxnVelocity",
    ruleLogic: "Flag when low_amount_txn_count_10min > 5 per card or user.",
    defaultAction: "ALERT",
    severity: "high"
  },
  {
    name: "Exact Round Amount Patterns",
    shortName: "Exact Round Amounts",
    description: "Transactions with unusually exact round amounts.",
    whyMalicious: "Often linked to money laundering or scripted fraud.",
    example: "100, 500, 1000 USD where merchant context isn't usual for such pricing.",
    ruleName: "Rule_RoundAmountOutlier",
    ruleLogic: "Flag when transaction_amount is multiple of 10/100 AND outside typical pattern for merchant / user.",
    defaultAction: "ALERT",
    severity: "medium"
  },
  {
    name: "Declined-Then-Approved Sequence",
    shortName: "Declined Followed by Approved",
    description: "High-value decline immediately followed by lower approved amount.",
    whyMalicious: "Indicates probing of credit limits or brute-force of amount.",
    example: "Decline at 5,000 USD followed by approval at 1,000 USD within minutes.",
    ruleName: "Rule_DeclineThenLowerApproval",
    ruleLogic: "Flag when a high-value decline is followed by a lower approved transaction within a short window.",
    defaultAction: "ALERT",
    severity: "medium"
  }
] AS p
MERGE (pattern:AnomalyPattern {name: p.name})
  ON CREATE SET pattern.short_name = p.shortName,
                pattern.description = p.description,
                pattern.why_malicious = p.whyMalicious,
                pattern.example = p.example,
                pattern.severity = p.severity;

MERGE (cat)-[:HAS_PATTERN]->(pattern)
MERGE (dom)-[:HAS_PATTERN]->(pattern);

MERGE (rule:DetectionRule {name: p.ruleName})
  ON CREATE SET rule.logic = p.ruleLogic,
                rule.severity = p.severity,
                rule.enabled = true;

MERGE (pattern)-[:DETECTED_BY]->(rule)
MERGE (rm)-[:INCORPORATES_RULE]->(rule);

MATCH (act:Action {name: p.defaultAction})
MERGE (rule)-[:TRIGGERS_ACTION]->(act);

MATCH (amt:DataElement {name: "transaction_amount"}),
      (mean:DataElement {name: "user_mean_amount"}),
      (sd:DataElement {name: "user_amount_std_dev"}),
      (lim:DataElement {name: "credit_limit"}),
      (status:DataElement {name: "transaction_status"})
WITH rule, p, amt, mean, sd, lim, status
CALL {
  WITH rule, p, amt, mean, sd, lim, status
  WHERE p.ruleName = "Rule_HighValue_vs_UserBaseline"
  MERGE (rule)-[:USES_DATA]->(amt)
  MERGE (rule)-[:USES_DATA]->(mean)
  MERGE (rule)-[:USES_DATA]->(sd)
  MERGE (rule)-[:USES_DATA]->(lim)
  RETURN 0 AS _
}
CALL {
  WITH rule, p, amt
  WHERE p.ruleName = "Rule_MicroTxnVelocity"
  MATCH (cnt:DataElement {name: "txn_count_window"})
  MERGE (rule)-[:USES_DATA]->(amt)
  MERGE (rule)-[:USES_DATA]->(cnt)
  RETURN 0 AS _
}
CALL {
  WITH rule, p, amt
  WHERE p.ruleName = "Rule_RoundAmountOutlier"
  MERGE (rule)-[:USES_DATA]->(amt)
  RETURN 0 AS _
}
CALL {
  WITH rule, p, amt, status
  WHERE p.ruleName = "Rule_DeclineThenLowerApproval"
  MERGE (rule)-[:USES_DATA]->(amt)
  MERGE (rule)-[:USES_DATA]->(status)
  RETURN 0 AS _
}
RETURN DISTINCT cat.name AS category, collect(pattern.name) AS patterns;

// 2. FREQUENCY AND VELOCITY ANOMALIES
MATCH (cat2:AnomalyCategory {name: "Frequency and Velocity Anomalies"})
WITH cat2

UNWIND [
  {
    name: "High Velocity Transactions",
    shortName: "High Velocity",
    description: "Rapid succession of many transactions.",
    whyMalicious: "Indicates card stuffing or automated bot exploitation.",
    example: "10+ transactions in an hour across different merchants.",
    ruleName: "Rule_HighVelocityTxn",
    ruleLogic: "Flag when txn_velocity_per_hour exceeds user or global threshold (e.g., >10).",
    defaultAction: "CHALLENGE_AUTH",
    severity: "high"
  },
  {
    name: "Burst After Inactivity",
    shortName: "Burst Activity After Inactivity",
    description: "Sudden spike of activity after dormancy.",
    whyMalicious: "Suggests activation of stolen/dormant accounts.",
    example: "20 transactions in a day after months of no activity.",
    ruleName: "Rule_BurstAfterDormant",
    ruleLogic: "Flag when account_dormancy_days exceeds threshold and txn_count_window is high shortly after.",
    defaultAction: "ALERT",
    severity: "high"
  },
  {
    name: "Repeated Declines Then Success",
    shortName: "Repeated Declines",
    description: "Multiple failed attempts followed by a success.",
    whyMalicious: "Indicates brute-force of card details or CVV.",
    example: "3–5 declines then a successful transaction in the same session.",
    ruleName: "Rule_RepeatedDeclines",
    ruleLogic: "Flag when decline_count_window >= 3 and followed by approval.",
    defaultAction: "LOCK_ACCOUNT",
    severity: "critical"
  },
  {
    name: "Bust-Out Fraud Pattern",
    shortName: "Bust-Out Fraud",
    description: "Gradual increase in spend leading to maxing out card with no repayments.",
    whyMalicious: "Intentional default after building credit history.",
    example: "Slowly increasing spend over months, then large purchases followed by no payments.",
    ruleName: "Rule_BustOutTrajectory",
    ruleLogic: "Batch analysis of spend trajectory vs repayment_history_score and outstanding_balance/credit_limit ratio.",
    defaultAction: "ALERT",
    severity: "high"
  }
] AS p2
MERGE (pattern:AnomalyPattern {name: p2.name})
  ON CREATE SET pattern.short_name = p2.shortName,
                pattern.description = p2.description,
                pattern.why_malicious = p2.whyMalicious,
                pattern.example = p2.example,
                pattern.severity = p2.severity;

MERGE (cat2)-[:HAS_PATTERN]->(pattern)
MERGE (dom)-[:HAS_PATTERN]->(pattern);

MERGE (rule:DetectionRule {name: p2.ruleName})
  ON CREATE SET rule.logic = p2.ruleLogic,
                rule.severity = p2.severity,
                rule.enabled = true;

MERGE (pattern)-[:DETECTED_BY]->(rule)
MERGE (rm)-[:INCORPORATES_RULE]->(rule);

MATCH (act:Action {name: p2.defaultAction})
MERGE (rule)-[:TRIGGERS_ACTION]->(act);

// 3. LOCATION-BASED ANOMALIES
MATCH (cat3:AnomalyCategory {name: "Location-Based Anomalies"})
WITH cat3

UNWIND [
  {
    name: "Geographic Jumps",
    shortName: "Geographic Jumps",
    description: "Transactions from distant locations in short time.",
    whyMalicious: "Impossible travel speed implies cloning or remote fraud.",
    example: "New York then Paris within 1 hour.",
    ruleName: "Rule_ImpossibleTravel",
    ruleLogic: "Flag when geo_travel_speed_kmph exceeds threshold (e.g., >1000 km/h).",
    defaultAction: "CHALLENGE_AUTH",
    severity: "high"
  },
  {
    name: "High-Risk Locations",
    shortName: "High-Risk Locations",
    description: "Activity from countries/regions with high fraud risk.",
    whyMalicious: "Correlation with fraud hotspots or sanctions.",
    example: "Transactions from blacklisted countries or IP ranges.",
    ruleName: "Rule_HighRiskGeo",
    ruleLogic: "Flag transactions with high geo risk score or appearing on sanctioned lists.",
    defaultAction: "ALERT",
    severity: "high"
  },
  {
    name: "Billing vs Transaction Location Mismatch",
    shortName: "Mismatch Billing vs Location",
    description: "Transaction location far from billing address with no travel pattern.",
    whyMalicious: "Typical for stolen card details used remotely.",
    example: "Billing ZIP in US, transaction in foreign country with no prior travel.",
    ruleName: "Rule_LocationBillingMismatch",
    ruleLogic: "Flag when geo_location is distant from billing_zip and not explained by travel history.",
    defaultAction: "ALERT",
    severity: "medium"
  },
  {
    name: "VPN or Proxy Location",
    shortName: "VPN or Proxy Detection",
    description: "Transactions routed through anonymizing services.",
    whyMalicious: "Hiding origin to avoid geo-filters.",
    example: "IP associated with known VPN/proxy providers.",
    ruleName: "Rule_VPNProxy",
    ruleLogic: "Flag IPs with proxy indicators or low reliability from threat intelligence.",
    defaultAction: "CHALLENGE_AUTH",
    severity: "high"
  }
] AS p3
MERGE (pattern:AnomalyPattern {name: p3.name})
  ON CREATE SET pattern.short_name = p3.shortName,
                pattern.description = p3.description,
                pattern.why_malicious = p3.whyMalicious,
                pattern.example = p3.example,
                pattern.severity = p3.severity;

MERGE (cat3)-[:HAS_PATTERN]->(pattern)
MERGE (dom)-[:HAS_PATTERN]->(pattern);

MERGE (rule:DetectionRule {name: p3.ruleName})
  ON CREATE SET rule.logic = p3.ruleLogic,
                rule.severity = p3.severity,
                rule.enabled = true;

MERGE (pattern)-[:DETECTED_BY]->(rule)
MERGE (rm)-[:INCORPORATES_RULE]->(rule);

MATCH (act:Action {name: p3.defaultAction})
MERGE (rule)-[:TRIGGERS_ACTION]->(act);

// 4. TIME-BASED ANOMALIES
MATCH (cat4:AnomalyCategory {name: "Time-Based Anomalies"})
WITH cat4

UNWIND [
  {
    name: "Off-Hour Transactions",
    shortName: "Off-Hour Transactions",
    description: "Activity at unusual times for the user profile.",
    whyMalicious: "Fraudsters operate when detection is less likely.",
    example: "3 AM purchases for typically daytime-only users.",
    ruleName: "Rule_OffHourActivity",
    ruleLogic: "Flag when transaction hour deviates strongly from user_time_profile.",
    defaultAction: "ALERT",
    severity: "medium"
  },
  {
    name: "Weekend vs Weekday Shift",
    shortName: "Weekend vs Weekday Mismatches",
    description: "Sudden change in day-of-week behavior.",
    whyMalicious: "Deviates from lifestyle patterns and normal spend cycles.",
    example: "High weekday spend for a normally weekend-active user.",
    ruleName: "Rule_WeekdayWeekendShift",
    ruleLogic: "Flag when day-of-week activity diverges from historical pattern.",
    defaultAction: "MONITOR",
    severity: "low"
  },
  {
    name: "Seasonal Deviations",
    shortName: "Seasonal Deviations",
    description: "Unusual activity relative to seasonal norms.",
    whyMalicious: "Fraud exploiting off-season or distracting periods.",
    example: "Luxury purchases in January for budget-conscious profile.",
    ruleName: "Rule_SeasonalOutlier",
    ruleLogic: "Batch check of seasonal trend deviations.",
    defaultAction: "ALERT",
    severity: "medium"
  },
  {
    name: "Rapid Time Zone Shifts",
    shortName: "Rapid Time Zone Shifts",
    description: "Inconsistent time-zone patterns suggesting spoofing.",
    whyMalicious: "Indicates manipulated device or synthetic sessions.",
    example: "Abrupt jumps in client vs server timestamps.",
    ruleName: "Rule_TimeZoneInconsistency",
    ruleLogic: "Flag inconsistent device/server timestamps suggesting time spoofing.",
    defaultAction: "ALERT",
    severity: "medium"
  }
] AS p4
MERGE (pattern:AnomalyPattern {name: p4.name})
  ON CREATE SET pattern.short_name = p4.shortName,
                pattern.description = p4.description,
                pattern.why_malicious = p4.whyMalicious,
                pattern.example = p4.example,
                pattern.severity = p4.severity;

MERGE (cat4)-[:HAS_PATTERN]->(pattern)
MERGE (dom)-[:HAS_PATTERN]->(pattern);

MERGE (rule:DetectionRule {name: p4.ruleName})
  ON CREATE SET rule.logic = p4.ruleLogic,
                rule.severity = p4.severity,
                rule.enabled = true;

MERGE (pattern)-[:DETECTED_BY]->(rule)
MERGE (rm)-[:INCORPORATES_RULE]->(rule);

MATCH (act:Action {name: p4.defaultAction})
MERGE (rule)-[:TRIGGERS_ACTION]->(act);

// 5. MERCHANT-RELATED ANOMALIES
MATCH (cat5:AnomalyCategory {name: "Merchant-Related Anomalies"})
WITH cat5

UNWIND [
  {
    name: "High-Risk Merchants",
    shortName: "High-Risk Merchants",
    description: "Transactions at merchants with known high fraud rates.",
    whyMalicious: "Common channels for laundering or testing.",
    example: "Online gambling or adult content merchants with poor history.",
    ruleName: "Rule_HighRiskMCC",
    ruleLogic: "Flag when merchant_category_code has high mcc_risk_score.",
    defaultAction: "ALERT",
    severity: "high"
  },
  {
    name: "Unusual Merchant Type",
    shortName: "New or Unusual Merchants",
    description: "First-time merchants that deviate from user's profile.",
    whyMalicious: "Could indicate compromise and new fraud use cases.",
    example: "Sudden electronics purchases for a groceries-only profile.",
    ruleName: "Rule_UnusualMerchantCategory",
    ruleLogic: "Detect high divergence in merchant_category distribution.",
    defaultAction: "MONITOR",
    severity: "medium"
  },
  {
    name: "Merchant Name Variations",
    shortName: "Merchant Name Variations",
    description: "Slight variations in merchant names mimicking legit ones.",
    whyMalicious: "Phishing merchants impersonating real brands.",
    example: "\"Amaz0n\" instead of \"Amazon\".",
    ruleName: "Rule_MerchantNameSimilarity",
    ruleLogic: "Flag when merchant name is string-similar to known brands but not exact.",
    defaultAction: "ALERT",
    severity: "high"
  },
  {
    name: "Cross-Border Merchants",
    shortName: "Cross-Border Merchants",
    description: "International merchants inconsistent with travel history.",
    whyMalicious: "Common in card-not-present international fraud.",
    example: "Foreign transaction without any travel markers.",
    ruleName: "Rule_CrossBorderWithoutTravel",
    ruleLogic: "Flag non-domestic MCCs when no travel patterns exist for user.",
    defaultAction: "ALERT",
    severity: "medium"
  }
] AS p5
MERGE (pattern:AnomalyPattern {name: p5.name})
  ON CREATE SET pattern.short_name = p5.shortName,
                pattern.description = p5.description,
                pattern.why_malicious = p5.whyMalicious,
                pattern.example = p5.example,
                pattern.severity = p5.severity;

MERGE (cat5)-[:HAS_PATTERN]->(pattern)
MERGE (dom)-[:HAS_PATTERN]->(pattern);

MERGE (rule:DetectionRule {name: p5.ruleName})
  ON CREATE SET rule.logic = p5.ruleLogic,
                rule.severity = p5.severity,
                rule.enabled = true;

MERGE (pattern)-[:DETECTED_BY]->(rule)
MERGE (rm)-[:INCORPORATES_RULE]->(rule);

MATCH (act:Action {name: p5.defaultAction})
MERGE (rule)-[:TRIGGERS_ACTION]->(act);

// 6. BEHAVIORAL AND USER PROFILE DEVIATIONS
MATCH (cat6:AnomalyCategory {name: "Behavioral and User Profile Deviations"})
WITH cat6

UNWIND [
  {
    name: "Spend Category Shift",
    shortName: "Category Shifts",
    description: "Sudden change in spending categories.",
    whyMalicious: "Fraudsters have different purchase intents than real users.",
    example: "Shift from food/groceries to electronics/travel.",
    ruleName: "Rule_SpendCategoryShift",
    ruleLogic: "Flag high category_distribution_divergence between current and baseline profile.",
    defaultAction: "MONITOR",
    severity: "medium"
  },
  {
    name: "New Device Fingerprint",
    shortName: "Device Fingerprint Changes",
    description: "New device or browser not seen before.",
    whyMalicious: "Suggests session hijacking or new fraud device.",
    example: "New device_fingerprint in high-value transaction.",
    ruleName: "Rule_NewDeviceHighValue",
    ruleLogic: "Flag high-value transaction from unseen device_fingerprint.",
    defaultAction: "CHALLENGE_AUTH",
    severity: "high"
  },
  {
    name: "No Authentication When Expected",
    shortName: "No Authentication Attempts",
    description: "Bypassing 3D Secure or auth flows without reason.",
    whyMalicious: "Exploiting weaker auth flows or exemptions.",
    example: "High-risk CNP purchase with no 3DS challenge.",
    ruleName: "Rule_MissingStrongAuth",
    ruleLogic: "Flag risky transactions that skip expected auth_method.",
    defaultAction: "BLOCK_TRANSACTION",
    severity: "high"
  },
  {
    name: "Linked Account Anomalies",
    shortName: "Linked Account Anomalies",
    description: "Suspicious patterns across multiple accounts or cards.",
    whyMalicious: "Indicates coordinated attacks or large-scale testing.",
    example: "Same IP hitting multiple cards for similar amounts.",
    ruleName: "Rule_LinkedAccountGraphPattern",
    ruleLogic: "Use graph analysis to flag shared attributes (IP, device, merchant).",
    defaultAction: "ALERT",
    severity: "critical"
  }
] AS p6
MERGE (pattern:AnomalyPattern {name: p6.name})
  ON CREATE SET pattern.short_name = p6.shortName,
                pattern.description = p6.description,
                pattern.why_malicious = p6.whyMalicious,
                pattern.example = p6.example,
                pattern.severity = p6.severity;

MERGE (cat6)-[:HAS_PATTERN]->(pattern)
MERGE (dom)-[:HAS_PATTERN]->(pattern);

MERGE (rule:DetectionRule {name: p6.ruleName})
  ON CREATE SET rule.logic = p6.ruleLogic,
                rule.severity = p6.severity,
                rule.enabled = true;

MERGE (pattern)-[:DETECTED_BY]->(rule)
MERGE (rm)-[:INCORPORATES_RULE]->(rule);

MATCH (act:Action {name: p6.defaultAction})
MERGE (rule)-[:TRIGGERS_ACTION]->(act);

// 7. CONTEXTUAL AND NETWORK ANOMALIES
MATCH (cat7:AnomalyCategory {name: "Contextual and Network Anomalies"})
WITH cat7

UNWIND [
  {
    name: "IP Address Mismatch",
    shortName: "IP Address Mismatches",
    description: "IP not matching user's usual network or region.",
    whyMalicious: "Suggests VPN, spoofing or remote compromise.",
    example: "IP from foreign region unknown to user.",
    ruleName: "Rule_IPMismatch",
    ruleLogic: "Flag when ip_reputation_score is low or IP deviates from historical IP clusters.",
    defaultAction: "CHALLENGE_AUTH",
    severity: "high"
  },
  {
    name: "Suspicious Referrer Origin",
    shortName: "Suspicious Referrers",
    description: "Transactions originating from shady websites or email links.",
    whyMalicious: "Typical of phishing flows.",
    example: "Referrer domain in phishing blocklists.",
    ruleName: "Rule_SuspiciousReferrer",
    ruleLogic: "Flag when referrer is on threat lists or low trust score.",
    defaultAction: "ALERT",
    severity: "medium"
  },
  {
    name: "Scripted Data Entry Pattern",
    shortName: "Data Entry Patterns",
    description: "Rapid, non-human typing patterns.",
    whyMalicious: "Indicates bots or automated scripts.",
    example: "No natural keystroke delays or copy-paste behavior.",
    ruleName: "Rule_BotLikeEntry",
    ruleLogic: "Flag transactions with abnormal typing_pattern_score.",
    defaultAction: "ALERT",
    severity: "high"
  },
  {
    name: "Compromised Card Indicator",
    shortName: "Compromised Card Indicators",
    description: "Card matches known breach lists.",
    whyMalicious: "Post-breach exploitation of exposed cards.",
    example: "Card found on dark web or breach dataset.",
    ruleName: "Rule_KnownCompromisedCard",
    ruleLogic: "Flag when card_breach_flag = true via threat intelligence feeds.",
    defaultAction: "LOCK_ACCOUNT",
    severity: "critical"
  }
] AS p7
MERGE (pattern:AnomalyPattern {name: p7.name})
  ON CREATE SET pattern.short_name = p7.shortName,
                pattern.description = p7.description,
                pattern.why_malicious = p7.whyMalicious,
                pattern.example = p7.example,
                pattern.severity = p7.severity;

MERGE (cat7)-[:HAS_PATTERN]->(pattern)
MERGE (dom)-[:HAS_PATTERN]->(pattern);

MERGE (rule:DetectionRule {name: p7.ruleName})
  ON CREATE SET rule.logic = p7.ruleLogic,
                rule.severity = p7.severity,
                rule.enabled = true;

MERGE (pattern)-[:DETECTED_BY]->(rule)
MERGE (rm)-[:INCORPORATES_RULE]->(rule);

MATCH (act:Action {name: p7.defaultAction})
MERGE (rule)-[:TRIGGERS_ACTION]->(act);

