export type JiraStatus = {
  configured: boolean
  base_url: string | null
  deployment: 'cloud' | 'data_center' | null
  acceptance_criteria_field: string | null
  default_jql: string
  note: string
}

export type JiraIssuePreview = {
  key: string
  project_key: string | null
  title: string
  description: string
  acceptance_criteria: string[]
  criteria_source: 'field' | 'description' | 'none'
  status: string | null
  issue_type: string | null
  url: string
  warnings: string[]
  already_imported: boolean
  stored_version: number
}

export type JiraImportResult = {
  issue_key: string
  status: 'imported' | 'unchanged' | 'failed'
  analysis_version: number | null
  title: string | null
  warnings: string[]
  error: string | null
}
