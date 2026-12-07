import { useState } from 'react'
import { AppHeader } from './components/layout/AppHeader'
import type { PageId } from './components/layout/AppHeader'
import { HomePage } from './pages/HomePage'
import { HowItWorksPage } from './pages/HowItWorksPage'
import { AutomationMappingPage } from './pages/AutomationMappingPage'
import { FinalQaReportPage } from './pages/FinalQaReportPage'
import { QaExecutionPage } from './pages/QaExecutionPage'
import { QaReviewPage } from './pages/QaReviewPage'
import { ReportsPage } from './pages/ReportsPage'
import { RequirementAnalysisPage } from './pages/RequirementAnalysisPage'
import { StoriesPage } from './pages/StoriesPage'
import { TestCaseGenerationPage } from './pages/TestCaseGenerationPage'

function App() {
  const [page, setPage] = useState<PageId>('home')
  const [reportStoryId, setReportStoryId] = useState<string | null>(null)

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900">
      <AppHeader
        current={page}
        onNavigate={(next) => {
          setReportStoryId(null)
          setPage(next)
        }}
      />
      {page === 'home' ? <HomePage /> : null}
      {page === 'how-it-works' ? <HowItWorksPage onNavigate={setPage} /> : null}
      {page === 'requirements' ? (
        <RequirementAnalysisPage onNavigateToTestCases={() => setPage('test-cases')} />
      ) : null}
      {page === 'stories' ? (
        <StoriesPage
          onNavigateToTestCases={() => setPage('test-cases')}
          onNavigateToQaReview={() => setPage('qa-review')}
          onOpenReport={(storyId) => {
            setReportStoryId(storyId)
            setPage('reports')
          }}
        />
      ) : null}
      {page === 'test-cases' ? (
        <TestCaseGenerationPage onNavigateToQaReview={() => setPage('qa-review')} />
      ) : null}
      {page === 'qa-review' ? <QaReviewPage /> : null}
      {page === 'qa-execution' ? <QaExecutionPage /> : null}
      {page === 'automation-mapping' ? <AutomationMappingPage /> : null}
      {page === 'reports' ? <ReportsPage key={reportStoryId ?? 'summary'} initialStoryId={reportStoryId} /> : null}
      {page === 'final-qa-report' ? <FinalQaReportPage /> : null}
    </div>
  )
}

export default App
