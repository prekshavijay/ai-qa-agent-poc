export type MappingStatus = 'mapped' | 'unmapped' | 'needs_review' | 'disabled'

export type AutomationFramework = 'playwright' | 'pytest'

export type AutomationType = 'UI' | 'API' | 'integration' | 'unit'

export type AutomationClassification = 'automated' | 'manual_only'

export type AutomationMapping = {
  mapping_id: string
  story_id: string
  test_case_id: string
  approved_version_id: number
  approved_version_number: number
  framework: AutomationFramework
  script_path: string
  test_identifier: string
  mapping_status: MappingStatus
  automation_type: AutomationType
  automation_classification: AutomationClassification
  created_at: string
  updated_at: string
}

export type DiscoveredScript = {
  framework: AutomationFramework
  script_path: string
  test_identifier: string
  automation_type: AutomationType
  tags: string[]
  referenced_test_case_ids: string[]
}

export type MappingSuggestion = {
  test_case_id: string
  approved_version_id: number
  approved_version_number: number
  title: string
  framework: AutomationFramework
  script_path: string
  test_identifier: string
  automation_type: AutomationType
  match_reason: string
  suggested_status: MappingStatus
  automation_classification: AutomationClassification
}

export type ApprovedCaseMappingSummary = {
  test_case_id: string
  title: string
  approved_version_id: number
  approved_version_number: number
  automation_classification: AutomationClassification
  mapping_status: MappingStatus
  mappings: AutomationMapping[]
}

export type StoryAutomationMapping = {
  story_id: string
  approved_count: number
  automated_count: number
  manual_only_count: number
  needs_review_count: number
  disabled_count: number
  test_cases: ApprovedCaseMappingSummary[]
}

export type DiscoverMappingsResponse = {
  story_id: string
  scanned_roots: string[]
  discovered_scripts: DiscoveredScript[]
  suggestions: MappingSuggestion[]
  test_cases: ApprovedCaseMappingSummary[]
  note: string
}

export type CreateAutomationMappingRequest = {
  story_id: string
  test_case_id: string
  framework: AutomationFramework
  script_path: string
  test_identifier: string
  mapping_status: Exclude<MappingStatus, 'unmapped'>
  automation_type: AutomationType
}

export type UpdateAutomationMappingRequest = {
  framework?: AutomationFramework
  script_path?: string
  test_identifier?: string
  mapping_status?: Exclude<MappingStatus, 'unmapped'>
  automation_type?: AutomationType
}

export type AutomationMappingHealth = {
  status: 'ok'
  module: 'automation_mapping'
  note: string
}
