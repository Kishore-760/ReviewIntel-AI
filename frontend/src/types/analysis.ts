export type ReviewSourceName =
  | "google-play"
  | "app-store"
  | "reddit"
  | "youtube"
  | "trustpilot"
  | "authorized-website"
  | "csv";

export type SourceIdentifiers = {
  google_play_package_name?: string;
  app_store_id?: string;
  youtube_video_ids?: string[];
  youtube_channel_id?: string;
  trustpilot_business_unit_id?: string;
  authorized_website_entity_id?: string;
};

export type AnalysisCreateRequest = {
  company_name?: string;
  product_name?: string;
  website_url?: string;
  industry?: string;
  product_category?: string;
  period_start?: string;
  period_end?: string;
  requested_sources: ReviewSourceName[];
  source_identifiers?: SourceIdentifiers;
};

export type AnalysisSource = {
  platform: string;
  status: string;
  reviews_found: number;
  error_message: string | null;
};

export type CsvImportResult = {
  imported_count: number;
  duplicate_count: number;
  skipped_outside_period_count: number;
  skipped_undated_count: number;
  total_reviews: number;
  source_counts: Record<string, number>;
};

export type Analysis = {
  id: string;
  subject_name: string;
  company_name: string | null;
  product_name: string | null;
  website_url: string | null;
  industry: string | null;
  product_category: string | null;
  period_start: string | null;
  period_end: string | null;
  requested_sources: ReviewSourceName[];
  status: "awaiting_collection" | "reviews_imported" | string;
  created_at: string;
  sources: AnalysisSource[];
};

export type AnalysisHistoryItem = Analysis & {
  review_count: number;
};

export type AnalysisHistory = {
  items: AnalysisHistoryItem[];
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
};

export type ComparisonSource = {
  platform: string;
  status: string;
  review_count: number;
};

export type ComparisonCategory = {
  name: string;
  positive: number;
  negative: number;
  neutral: number;
  total: number;
};

export type ComparisonInsight = {
  title: string;
  description: string;
  evidence_count: number;
  source_urls: string[];
};

export type ComparisonMonth = {
  month: string;
  total_reviews: number;
  average_rating: number | null;
  analyzed_reviews: number;
  positive_percent: number;
  negative_percent: number;
  neutral_percent: number;
};

export type ComparisonSide = {
  analysis_id: string;
  subject_name: string;
  status: string;
  total_reviews: number;
  analyzed_reviews: number;
  average_rating: number | null;
  rated_review_count: number;
  positive_count: number;
  negative_count: number;
  neutral_count: number;
  positive_percent: number;
  negative_percent: number;
  neutral_percent: number;
  rating_distribution: Record<string, number>;
  category_distribution: ComparisonCategory[];
  review_volume: ComparisonMonth[];
  sources: ComparisonSource[];
  complaints: ComparisonInsight[];
  strengths: ComparisonInsight[];
};

export type Comparison = {
  period_start: string;
  period_end: string;
  analysis_a: ComparisonSide;
  analysis_b: ComparisonSide;
  coverage_note: string;
};

export type ReviewRecord = {
  id: string;
  text: string;
  rating: number | null;
  review_date: string | null;
  source: string;
  review_url: string | null;
  product_version: string | null;
  provenance: string;
  is_demo: boolean;
  sentiment: "positive" | "negative" | "neutral" | null;
  categories: string[];
};

export type ReviewPage = {
  items: ReviewRecord[];
  page: number;
  page_size: number;
  total_items: number;
  total_pages: number;
  available_sources: string[];
  available_categories: string[];
  available_sentiments: string[];
};

export type ReviewFilters = {
  search?: string;
  source?: string;
  rating?: string;
  sentiment?: string;
  category?: string;
  date_from?: string;
  date_to?: string;
  page?: number;
  page_size?: number;
};

export type SentimentRun = {
  analysis_id: string;
  status: string;
  model_name: string;
};

export type SentimentCategory = {
  name: string;
  normalized_name: string;
  review_count: number;
  positive: number;
  negative: number;
  neutral: number;
};

export type SentimentResults = {
  analysis_id: string;
  status: string;
  error_message: string | null;
  total_reviews: number;
  analyzed_reviews: number;
  positive_count: number;
  negative_count: number;
  neutral_count: number;
  positive_percent: number;
  negative_percent: number;
  neutral_percent: number;
  average_rating: number | null;
  rated_review_count: number;
  model_name: string;
  model_version: string;
  categories: SentimentCategory[];
};

export type AnalyticsCountBucket = {
  label: string;
  count: number;
};

export type AnalyticsRatingBucket = {
  rating: number;
  count: number;
};

export type AnalyticsCategory = SentimentCategory;

export type AnalyticsVolumeMonth = {
  month: string;
  total: number;
  positive: number;
  negative: number;
  neutral: number;
  unclassified: number;
};

export type AnalysisAnalytics = {
  analysis_id: string;
  subject_name: string;
  status: string;
  total_reviews: number;
  analyzed_reviews: number;
  unanalyzed_reviews: number;
  average_rating: number | null;
  rated_review_count: number;
  positive_count: number;
  negative_count: number;
  neutral_count: number;
  positive_percent: number;
  negative_percent: number;
  neutral_percent: number;
  sentiment_distribution: AnalyticsCountBucket[];
  rating_distribution: AnalyticsRatingBucket[];
  category_distribution: AnalyticsCategory[];
  review_volume: AnalyticsVolumeMonth[];
  source_distribution: AnalyticsCountBucket[];
};

export type InsightEvidence = {
  review_id: string;
  text_excerpt: string;
  source: string;
  review_url: string | null;
  review_date: string | null;
  rating: number | null;
  sentiment: "positive" | "negative" | "neutral" | "unknown";
  is_demo: boolean;
};

export type BusinessInsight = {
  id: string;
  kind: string;
  title: string;
  description: string;
  priority: string | null;
  is_ai_generated: boolean;
  category: string | null;
  supporting_reviews: InsightEvidence[];
};

export type InsightResults = {
  analysis_id: string;
  subject_name: string;
  status: string;
  generated_at: string | null;
  method: string;
  observed_count: number;
  recommendation_count: number;
  insights: BusinessInsight[];
};

export type ReportSection =
  | "executive_summary"
  | "company_overview"
  | "methodology"
  | "source_summary"
  | "rating_analysis"
  | "sentiment_analysis"
  | "category_analysis"
  | "positive_feedback"
  | "negative_feedback"
  | "neutral_feedback"
  | "major_complaints"
  | "customer_experience"
  | "product_strengths"
  | "areas_for_improvement"
  | "recommendations"
  | "conclusion"
  | "appendix";

export type ReportOptions = {
  format: "pdf" | "docx";
  period_start?: string;
  period_end?: string;
  sources: string[];
  sections: ReportSection[];
  include_charts: boolean;
  include_recommendations: boolean;
  include_sample_reviews: boolean;
};

export type GeneratedReport = {
  id: string;
  analysis_id: string;
  format: "pdf" | "docx";
  status: string;
  options: Record<string, unknown>;
  error_message: string | null;
  created_at: string;
  updated_at: string;
  download_url: string | null;
};

export type GeneratedReportList = {
  items: GeneratedReport[];
  total_items: number;
};
