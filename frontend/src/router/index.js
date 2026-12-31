import { createRouter, createWebHistory } from 'vue-router'
import axios from 'axios'
import Welcome from '../views/Welcome.vue'
import MigrationIntake from '../views/MigrationIntake.vue'
import MigrationPortfolio from '../views/MigrationPortfolio.vue'
import LeadershipDashboard from '../views/LeadershipDashboard.vue'
import MigrationChatbot from '../views/MigrationChatbot.vue'
import FpoMapping from '../views/FpoMapping.vue'
import ProductOwnership from '../views/ProductOwnership.vue'
import GscSiteMapping from '../views/GscSiteMapping.vue'
import ServiceCatalogue from '../views/ServiceCatalogue.vue'
import WorkingHours from '../views/WorkingHours.vue'
import MigrationIntakeSubmissions from '../views/MigrationIntakeSubmissions.vue'
import ApprovalWorkflow from '../views/ApprovalWorkflow.vue'
import ApprovalInput from '../views/ApprovalInput.vue'
import ProjectAttributesDatabase from '../views/ProjectAttributesDatabase.vue'
import UserNameList from '../views/UserNameList.vue'
import MigrationTeam from '../views/MigrationTeam.vue'
import AttributesAccessControl from '../views/AttributesAccessControl.vue'
import OpportunityAssessment from '../views/OpportunityAssessment.vue'
import ProjectGantt from '../views/ProjectGantt.vue'
import ProjectGanttAttributes from '../views/ProjectGanttAttributes.vue'
import BpmRofo from '../views/BpmRofo.vue'
import BpmActual from '../views/BpmActual.vue'
import ApprovalCycle from '../views/ApprovalCycle.vue'
import BusinessCase from '../views/BusinessCase.vue'
import BusinessCasesDatabase from '../views/BusinessCasesDatabase.vue'
import CostRatesDatabase from '../views/CostRatesDatabase.vue'
import ApprovalFinalReview from '../views/ApprovalFinalReview.vue'
import TollGates from '../views/TollGates.vue'
import ScopeStatement from '../views/ScopeStatement.vue'
import StakeholderRegistration from '../views/StakeholderRegistration.vue'
import StakeholderRegistrationsDatabase from '../views/StakeholderRegistrationsDatabase.vue'
import ScopeStatementsDatabase from '../views/ScopeStatementsDatabase.vue'
import ProjectCharter from '../views/ProjectCharter.vue'
import ProjectChartersDatabase from '../views/ProjectChartersDatabase.vue'
import Resources from '../views/Resources.vue'
import ProjectResources from '../views/ProjectResources.vue'
import BaselineKpis from '../views/BaselineKpis.vue'
import AccessEnablement from '../views/AccessEnablement.vue'
import BusinessImpactAnalysis from '../views/BusinessImpactAnalysis.vue'
import SafetyResilienceOverview from '../views/SafetyResilienceOverview.vue'
import MigrationSuccessPartnersHub from '../views/MigrationSuccessPartnersHub.vue'
import LearningCapabilityReadiness from '../views/LearningCapabilityReadiness.vue'
import LearningCapabilityProject from '../views/LearningCapabilityProject.vue'
import TaaPartnerView from '../views/TaaPartnerView.vue'
import PeopleConsultationCompliance from '../views/PeopleConsultationCompliance.vue'
import LessonsLearnt from '../views/LessonsLearnt.vue'
import LessonsLearntDatabase from '../views/LessonsLearntDatabase.vue'
import BauControls from '../views/BAUControls.vue'
import BauControlsDatabase from '../views/BAUControlsDatabase.vue'
import BaselineKpisDatabase from '../views/BaselineKpisDatabase.vue'
import MigrationIntakeOptions from '../views/MigrationIntakeOptions.vue'
import {
  canAccessAttributesTable,
  fetchMyAttributesAccess
} from '../utils/attributesAccess.js'

const ATTRIBUTE_ROUTE_KEYS = {
  '/fpo-mapping': 'fpo_mapping',
  '/product-ownership': 'product_ownership',
  '/gsc-site-mapping': 'gsc_site_mapping',
  '/service-catalogue': 'service_catalogue',
  '/working-hours': 'working_hours',
  '/migration-intake-submissions': 'migration_intake',
  '/approval-workflow': 'approval_workflow',
  '/input-for-approval': 'input_for_approval',
  '/project-gantt-attributes': 'project_gantt',
  '/bpm-rofo': 'bpm_rofo',
  '/bpm-actual': 'bpm_actual',
  '/attributes-access-control': 'access_control',
  '/scope-statements-database': 'scope_statement',
  '/stakeholder-registrations-database': 'stakeholder_registration',
  '/project-charters-database': 'project_charter',
  '/business-cases-database': 'business_case',
  '/cost-rates-database': 'cost_rates',
  '/user-name-list': 'user_name_list',
  '/migration-team': 'migration_team',
  '/lessons-learnt-database': 'lessons_learnt',
  '/bau-controls-database': 'bau_control_agreement',
  '/baseline-kpis-database': 'baseline_kpis',
  '/migration-intake-options': 'migration_intake_options'
}

const routes = [
  { path: '/migration-success-partners', name: 'MigrationSuccessPartnersHub', component: MigrationSuccessPartnersHub },
  { path: '/migration-success-partners/safety-resilience', name: 'SafetyResilienceOverview', component: SafetyResilienceOverview },
  { path: '/migration-success-partners/learning-development', name: 'LearningCapabilityReadiness', component: LearningCapabilityReadiness },
  { path: '/migration-success-partners/learning-development/:id', name: 'LearningCapabilityProject', component: LearningCapabilityProject },
  { path: '/migration-success-partners/talent-acquisition', name: 'TaaPartnerView', component: TaaPartnerView },
  { path: '/migration-dashboard/:id/business-impact-analysis', name: 'BusinessImpactAnalysis', component: BusinessImpactAnalysis },
  {
    path: '/migration-dashboard/:id/people-consultation-compliance',
    name: 'PeopleConsultationCompliance',
    component: PeopleConsultationCompliance
  },
  {
    path: '/migration-dashboard/:id/lessons-learnt',
    name: 'LessonsLearnt',
    component: LessonsLearnt
  },
  {
    path: '/migration-dashboard/:id/bau-controls',
    name: 'BauControls',
    component: BauControls
  },
  { path: '/resources', name: 'Resources', component: Resources },
  { path: '/migration-dashboard/:id/resources', name: 'ProjectResources', component: ProjectResources },
  { path: '/migration-dashboard/:id/baseline-kpis', name: 'BaselineKpis', component: BaselineKpis },
  { path: '/migration-dashboard/:id/access-enablement', name: 'AccessEnablement', component: AccessEnablement },
  { path: '/business-cases-database', name: 'BusinessCasesDatabase', component: BusinessCasesDatabase },
  { path: '/cost-rates-database', name: 'CostRatesDatabase', component: CostRatesDatabase },
  { path: '/user-name-list', name: 'UserNameList', component: UserNameList },
  { path: '/migration-team', name: 'MigrationTeam', component: MigrationTeam },
  { path: '/migration-dashboard/:id/project-charter', name: 'ProjectCharter', component: ProjectCharter },
  { path: '/project-charters-database', name: 'ProjectChartersDatabase', component: ProjectChartersDatabase },
  { path: '/', name: 'Welcome', component: Welcome },
  { path: '/testhome', name: 'TestHome', component: () => import('../views/TestHome.vue') },
  { path: '/welcome', redirect: '/' },
  { path: '/welcome-photo-demo', redirect: '/' },
  // Hidden for now — redirect direct URLs back to Welcome
  { path: '/future-service-model', redirect: '/' },
  { path: '/welcome2', redirect: '/' },
  { path: '/final-ci-review', redirect: '/' },
  { path: '/migration-intake', name: 'MigrationIntake', component: MigrationIntake },
  { path: '/migration-dashboard', name: 'MigrationDashboard', component: LeadershipDashboard },
  {
    path: '/migration-dashboard/:id(\\d+)',
    redirect: (to) => ({ path: '/toll-gates', query: { project: to.params.id } })
  },
  { path: '/approvals', name: 'LeadershipApprovals', component: LeadershipDashboard },
  {
    path: '/migration-dashboard/:id/opportunity-assessment',
    name: 'OpportunityAssessment',
    component: OpportunityAssessment
  },
  {
    path: '/migration-dashboard/:id/gantt',
    name: 'ProjectGantt',
    component: ProjectGantt
  },
  {
    path: '/migration-dashboard/:id/scope-statement',
    name: 'ScopeStatement',
    component: ScopeStatement
  },
  {
    path: '/migration-dashboard/:id/stakeholder-registration',
    name: 'StakeholderRegistration',
    component: StakeholderRegistration
  },
  {
    path: '/stakeholder-registrations-database',
    name: 'StakeholderRegistrationsDatabase',
    component: StakeholderRegistrationsDatabase
  },
  {
    path: '/migration-dashboard/:id/business-case',
    name: 'BusinessCase',
    component: BusinessCase
  },
  { path: '/project-dashboard', name: 'ProjectDashboard', component: MigrationPortfolio },
  { path: '/project-dashboard/:section', redirect: '/project-dashboard' },
  { path: '/migration-chatbot', name: 'MigrationChatbot', component: MigrationChatbot },
  { path: '/toll-gates', name: 'TollGates', component: TollGates },
  {
    path: '/project-attributes',
    name: 'ProjectAttributesDatabase',
    component: ProjectAttributesDatabase
  },
  { path: '/migration-intake-options', name: 'MigrationIntakeOptions', component: MigrationIntakeOptions },
  {
    path: '/lessons-learnt-database',
    name: 'LessonsLearntDatabase',
    component: LessonsLearntDatabase
  },
  {
    path: '/bau-controls-database',
    name: 'BauControlsDatabase',
    component: BauControlsDatabase
  },
  {
    path: '/baseline-kpis-database',
    name: 'BaselineKpisDatabase',
    component: BaselineKpisDatabase
  },
  { path: '/product-ownership', name: 'ProductOwnership', component: ProductOwnership },
  { path: '/gsc-site-mapping', name: 'GscSiteMapping', component: GscSiteMapping },
  { path: '/service-catalogue', name: 'ServiceCatalogue', component: ServiceCatalogue },
  { path: '/working-hours', name: 'WorkingHours', component: WorkingHours },
  {
    path: '/migration-intake-submissions',
    name: 'MigrationIntakeSubmissions',
    component: MigrationIntakeSubmissions
  },
  {
    path: '/approval-workflow',
    name: 'ApprovalWorkflow',
    component: ApprovalWorkflow
  },
  {
    path: '/input-for-approval',
    name: 'ApprovalInput',
    component: ApprovalInput
  },
  { path: '/fpo-mapping', name: 'FpoMapping', component: FpoMapping },
  {
    path: '/project-gantt-attributes',
    name: 'ProjectGanttAttributes',
    component: ProjectGanttAttributes
  },
  {
    path: '/bpm-rofo',
    name: 'BpmRofo',
    component: BpmRofo
  },
  {
    path: '/bpm-actual',
    name: 'BpmActual',
    component: BpmActual
  },
  {
    path: '/attributes-access-control',
    name: 'AttributesAccessControl',
    component: AttributesAccessControl
  },
  {
    path: '/scope-statements-database',
    name: 'ScopeStatementsDatabase',
    component: ScopeStatementsDatabase
  },
  { path: '/approval-cycle', name: 'ApprovalCycle', component: ApprovalCycle },
  {
    path: '/approval-cycle/:tray(gsc-head-1|elt)',
    name: 'FinalApprovalTray',
    component: () => import('../views/FinalApprovalTray.vue')
  },
  { path: '/migration-success-partners/business-performance-management', name: 'BudgetReview', component: () => import('../views/BudgetReview.vue') },
  { path: '/test1', redirect: { name: 'BudgetReview' } },
  {
    path: '/approval-cycle/review/:migrationRequestId/:role',
    name: 'ApprovalFinalReview',
    component: ApprovalFinalReview
  }
]

const router = createRouter({
  history: createWebHistory(),
  routes
})

router.beforeEach(async (to) => {
  if (to.name === 'BudgetReview') {
    try {
      await axios.get('/api/approval-cycle/budget-review-access/')
    } catch (error) {
      if ([401, 403].includes(error.response?.status)) {
        return { name: 'MigrationSuccessPartnersHub' }
      }
    }
  }

  // Project Attributes hub is available to anyone with any table access.
  if (to.path === '/project-attributes') {
    const access = await fetchMyAttributesAccess({ force: true })
    const hasDatabaseAccess = !!access?.is_super_admin || Object.values(access?.tables || {}).some(Boolean)
    if (!hasDatabaseAccess) {
      return { path: '/' }
    }
    return true
  }

  const tableKey = ATTRIBUTE_ROUTE_KEYS[to.path]
  if (!tableKey) return true
  // Always re-fetch so Access Control edits apply without a full app reload.
  const access = await fetchMyAttributesAccess({ force: true })
  if (!canAccessAttributesTable(access, tableKey)) {
    return access?.is_super_admin || Object.values(access?.tables || {}).some(Boolean)
      ? { path: '/project-attributes' }
      : { path: '/' }
  }
  return true
})

export default router
