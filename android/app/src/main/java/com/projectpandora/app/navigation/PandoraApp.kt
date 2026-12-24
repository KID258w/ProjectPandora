package com.projectpandora.app.navigation

import android.net.Uri
import androidx.activity.compose.LocalActivity
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.*
import androidx.compose.material3.Scaffold
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.LifecycleEventObserver
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.ViewModel
import androidx.lifecycle.ViewModelProvider
import androidx.lifecycle.viewmodel.compose.viewModel
import androidx.navigation.compose.*
import com.projectpandora.app.BuildConfig
import com.projectpandora.app.core.network.ApiClient
import com.projectpandora.app.core.network.data
import com.projectpandora.app.feature.account.*
import com.projectpandora.app.feature.ai.ApiAiAssistantRepository
import com.projectpandora.app.feature.ai.AiMapScreen
import com.projectpandora.app.feature.crm.CrmScreen
import com.projectpandora.app.feature.crm.CrmAccess
import com.projectpandora.app.feature.crm.CrmAuthorizationScreen
import com.projectpandora.app.feature.crm.CrmRepository
import com.projectpandora.app.feature.crm.deleteOrThrow
import com.projectpandora.app.feature.home.HomeScreen
import com.projectpandora.app.feature.logs.LogsScreen
import com.projectpandora.app.feature.logs.TagManagementScreen
import com.projectpandora.app.feature.organization.OrganizationMemberProfileScreen
import com.projectpandora.app.feature.organization.OrganizationRelationshipsScreen
import com.projectpandora.app.feature.profile.*
import com.projectpandora.app.feature.tasks.TaskCenterScreen
import com.projectpandora.app.feature.views.ViewsScreen
import com.projectpandora.app.PandoraPushManager
import com.projectpandora.app.ui.*
import com.projectpandora.app.ui.theme.PandoraColors as C
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

private object AccountRoute {
    const val LAUNCH = "launch"
    const val WELCOME = "welcome"
    const val LOGIN = "login"
    const val INFO = "personal-info"
    const val EDIT_INFO = "edit-personal-info"
    const val PROFILE_SAVED = "personal-info-saved"
    const val CHANGE_PASSWORD = "change-password"
    const val NOTIFICATIONS = "notifications"
    const val HELP = "help"
    const val TAGS = "tags"
    const val CRM_AUTHORIZATIONS = "crm-authorizations"
}

@Composable
fun PandoraApp(
    startupDelayMillis: Long = 1000L,
    accountRepository: AccountRepository? = null,
    openNotificationsRequestId: Int = 0,
) {
    val activity = LocalActivity.current
    val lifecycleOwner = LocalLifecycleOwner.current
    val context = LocalContext.current.applicationContext
    val tokenStorage = remember(context) { AndroidTokenStorage(context) }
    val preferences = remember(context) { AccountPreferences(context) }
    val businessApi = remember(tokenStorage) { ApiClient.createBusinessApi(tokenStorage) }
    val crmDeleteApi = remember(tokenStorage) { ApiClient.createCrmDeleteApi(tokenStorage) }
    val crmRepository = remember(businessApi, crmDeleteApi) { CrmRepository(businessApi, crmDeleteApi::deleteOrThrow) }
    val aiAssistantRepository = remember(tokenStorage, businessApi, context) {
        ApiAiAssistantRepository(
            businessApi = businessApi,
            streamingApi = ApiClient.createAiStreamingApi(tokenStorage),
            uploadApi = ApiClient.createAiAttachmentUploadApi(),
            contentResolver = context.contentResolver,
        )
    }
    val repository = remember(accountRepository, tokenStorage) {
        accountRepository ?: ApiAccountRepository(ApiClient.createAppAccountApi(tokenStorage), tokenStorage)
    }
    val requiresLocalNetworkPermission = remember(accountRepository) {
        accountRepository == null && LocalNetworkPermission.isRequired(BuildConfig.API_BASE_URL)
    }
    val factory = remember {
        object : ViewModelProvider.Factory {
            @Suppress("UNCHECKED_CAST")
            override fun <T : ViewModel> create(modelClass: Class<T>): T = AccountViewModel(repository) as T
        }
    }
    val model: AccountViewModel = viewModel(factory = factory)
    val nav = rememberNavController()
    var notificationRefreshKey by remember { mutableIntStateOf(0) }
    val entry by nav.currentBackStackEntryAsState()
    val route = entry?.destination?.route ?: AccountRoute.LAUNCH
    val selectedTab = MainTab.entries.find { it.route == route }
    var hideBottomBar by remember { mutableStateOf(false) }
    val user = model.user
    var crmAccess by remember(user?.userId) { mutableStateOf(CrmAccess.none(user?.userId)) }
    val canAccessCrm = user?.let { it.isActive && (it.role == "创始人" || crmAccess.hasAccess) } == true
    val coroutineScope = rememberCoroutineScope()
    var lastPushUserId by remember { mutableStateOf<Long?>(null) }
    val latestPushUserId by rememberUpdatedState(user?.userId)
    val latestLastPushUserId by rememberUpdatedState(lastPushUserId)
    val canViewOrganizationRelationships = user != null
    fun resetTo(destination: String) {
        nav.navigate(destination) { popUpTo(nav.graph.id) { inclusive = true }; launchSingleTop = true }
    }
    fun selectTab(tab: MainTab) {
        nav.navigate(tab.route) {
            popUpTo(MainTab.HOME.route) { saveState = true }
            launchSingleTop = true
            restoreState = true
        }
    }
    fun leaveTaskScreen() {
        notificationRefreshKey++
        nav.popBackStack()
    }
    suspend fun refreshCrmAccess() {
        val currentUser = user ?: return
        if (!currentUser.isActive) {
            crmAccess = CrmAccess.none(currentUser.userId)
            return
        }
        if (currentUser.role == "创始人") {
            crmAccess = CrmAccess.founder(currentUser.userId)
            return
        }
        try {
            crmAccess = CrmAccess.from(
                businessApi.get("api/v1/app/crm/access/").data(), currentUser.userId,
            )
        } catch (_: Exception) {
            crmAccess = CrmAccess.none(currentUser.userId)
        }
    }
    LaunchedEffect(user, route, model.initializing) {
        if (user != null && route == AccountRoute.LOGIN) {
            resetTo(MainTab.HOME.route)
        } else if (
            user == null && !model.initializing &&
            route !in setOf(AccountRoute.LAUNCH, AccountRoute.WELCOME, AccountRoute.LOGIN)
        ) {
            resetTo(AccountRoute.LOGIN)
        }
    }
    LaunchedEffect(user?.userId, route) {
        if (route == MainTab.VIEWS.route || route == AppRoute.CRM) refreshCrmAccess()
    }
    DisposableEffect(lifecycleOwner, user?.userId) {
        if (user != null) {
            val observer = LifecycleEventObserver { _, event ->
                if (event == Lifecycle.Event.ON_RESUME) coroutineScope.launch { refreshCrmAccess() }
            }
            lifecycleOwner.lifecycle.addObserver(observer)
            onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
        } else onDispose { }
    }
    LaunchedEffect(activity, accountRepository, model.initializing, user?.userId) {
        if (accountRepository == null && activity != null && !model.initializing) {
            val currentUserId = user?.userId
            if (currentUserId != null || lastPushUserId != null) {
                PandoraPushManager.syncAccount(activity, currentUserId)
            }
            lastPushUserId = currentUserId
        }
    }
    DisposableEffect(activity, lifecycleOwner, accountRepository, model.initializing) {
        if (accountRepository == null && activity != null && !model.initializing) {
            val observer = LifecycleEventObserver { _, event ->
                if (event == Lifecycle.Event.ON_RESUME) {
                    val currentUserId = latestPushUserId
                    if (currentUserId != null || latestLastPushUserId != null) {
                        PandoraPushManager.syncAccount(activity, currentUserId)
                    }
                }
            }
            lifecycleOwner.lifecycle.addObserver(observer)
            onDispose { lifecycleOwner.lifecycle.removeObserver(observer) }
        } else {
            onDispose { }
        }
    }
    LaunchedEffect(route) { hideBottomBar = false }
    LaunchedEffect(route, model.initializing, model.startupDestination) {
        if (route == AccountRoute.LAUNCH && !model.initializing) {
            // Wait for NavHost to install its graph before resetting the initial route.
            withFrameNanos { }
            delay(startupDelayMillis)
            val destination = when (model.startupDestination) {
                AccountStartupDestination.WELCOME -> AccountRoute.WELCOME
                AccountStartupDestination.LOGIN -> AccountRoute.LOGIN
                AccountStartupDestination.HOME -> MainTab.HOME.route
            }
            resetTo(destination)
        }
    }
    Box(Modifier.fillMaxSize().background(if (route == AccountRoute.LAUNCH) C.Amber else Color.White)
        .windowInsetsPadding(WindowInsets.safeDrawing)) {
        Scaffold(containerColor = Color.White, contentWindowInsets = WindowInsets(0, 0, 0, 0),
            bottomBar = { if (selectedTab != null && user != null && !hideBottomBar) PandoraBottomBar(selectedTab, ::selectTab) }) { padding ->
            NavHost(nav, startDestination = AccountRoute.LAUNCH, Modifier.padding(padding)) {
                composable(AccountRoute.LAUNCH) {
                    LaunchScreen()
                }
                composable(AccountRoute.WELCOME) { WelcomeScreen { nav.navigate(AccountRoute.LOGIN) } }
                composable(AccountRoute.LOGIN) { LoginScreen(model, requiresLocalNetworkPermission) }
                composable(MainTab.HOME.route) {
                    user?.let { HomeScreen(it, businessApi, { id -> nav.navigate("task-center/$id") },
                        { date -> if (date.isBlank()) selectTab(MainTab.LOGS) else nav.navigate("log-detail/$date") },
                        { id -> nav.navigate("approval-task/$id") },
                        notificationRefreshKey = notificationRefreshKey,
                        openNotificationsRequestId = openNotificationsRequestId) }
                }
                composable(MainTab.VIEWS.route) {
                    ViewsScreen(
                        api = businessApi,
                        canViewOrganization = canViewOrganizationRelationships,
                        onOpenTaskCenter = { nav.navigate(AppRoute.TASK_CENTER) },
                        onOpenOrganization = { nav.navigate("organization-relationships") },
                        onTask = { id, _ -> nav.navigate("task-center/$id") },
                        memberName = user?.name.orEmpty(),
                        onOpenCrm = if (canAccessCrm) ({ nav.navigate(AppRoute.CRM) }) else null,
                    )
                }
                composable(AppRoute.CRM) {
                    if (user != null) {
                        CrmScreen(repo = crmRepository, access = crmAccess, onBack = { nav.popBackStack() })
                    }
                }
                composable(AccountRoute.CRM_AUTHORIZATIONS) {
                    if (user?.role == "创始人") CrmAuthorizationScreen(crmRepository) { nav.popBackStack() }
                }
                composable("member-work-views/{memberId}?name={name}") { entry ->
                    val memberId = entry.arguments?.getString("memberId")?.toLongOrNull()
                    if (memberId != null) {
                        ViewsScreen(
                            api = businessApi,
                            canViewOrganization = canViewOrganizationRelationships,
                            onOpenTaskCenter = { nav.navigate(AppRoute.TASK_CENTER) },
                            onOpenOrganization = { nav.navigate("organization-relationships") },
                            onTask = { id, _ -> nav.navigate("work-view-task/$id") },
                            memberId = memberId,
                            memberName = entry.arguments?.getString("name").orEmpty(),
                            onBackToMember = { nav.popBackStack() },
                        )
                    }
                }
                composable(MainTab.LOGS.route) {
                    LogsScreen(businessApi, onFullscreenChange = { hideBottomBar = it })
                }
                composable("log-detail/{date}") { entry ->
                    LogsScreen(
                        businessApi,
                        initialDate = entry.arguments?.getString("date") ?: "",
                        onBack = { nav.popBackStack() },
                        onFullscreenChange = { hideBottomBar = it },
                    )
                }
                composable("organization-relationships") {
                    if (canViewOrganizationRelationships) {
                        OrganizationRelationshipsScreen(
                            api = businessApi,
                            onBack = { nav.popBackStack() },
                            onOpenMember = { memberId -> nav.navigate("organization-member/$memberId") },
                        )
                    }
                }
                composable("organization-member/{memberId}") { entry ->
                    val memberId = entry.arguments?.getString("memberId")?.toLongOrNull()
                    if (memberId != null) {
                        OrganizationMemberProfileScreen(
                            api = businessApi,
                            memberId = memberId,
                            onBack = { nav.popBackStack() },
                            onOpenTasks = { nav.navigate("subordinate-tasks/$it") },
                            onOpenLogs = { nav.navigate("subordinate-logs/$it") },
                            onOpenWorkViews = { id, name -> nav.navigate("member-work-views/$id?name=${Uri.encode(name)}") },
                        )
                    }
                }
                composable("subordinate-tasks/{memberId}") { entry ->
                    val memberId = entry.arguments?.getString("memberId")?.toLongOrNull()
                    if (memberId != null) TaskCenterScreen(businessApi, onBack = { nav.popBackStack() }, initialSubordinateId = memberId)
                }
                composable("subordinate-logs/{memberId}") { entry ->
                    val memberId = entry.arguments?.getString("memberId")?.toLongOrNull()
                    if (memberId != null) {
                        LogsScreen(
                            api = businessApi,
                            initialPersonId = memberId,
                            onBack = { nav.popBackStack() },
                            onFullscreenChange = { hideBottomBar = it },
                        )
                    }
                }
                composable(MainTab.AI_MAP.route) { AiMapScreen(aiAssistantRepository) }
                composable(MainTab.PROFILE.route) {
                    user?.let {
                        ProfileScreen(it, { nav.navigate(AccountRoute.INFO) }, { nav.navigate(AccountRoute.NOTIFICATIONS) },
                            { nav.navigate(AccountRoute.HELP) }, { model.logout(); resetTo(AccountRoute.LOGIN) }, { nav.navigate(AccountRoute.TAGS) },
                            onCrmAuthorizations = { nav.navigate(AccountRoute.CRM_AUTHORIZATIONS) },
                            avatarRepository = repository)
                    }
                }
                composable(AccountRoute.INFO) {
                    user?.let {
                        PersonalInfoScreen(
                            user = it,
                            onBack = { nav.popBackStack() },
                            onEdit = { nav.navigate(AccountRoute.EDIT_INFO) },
                            onChangePassword = { nav.navigate(AccountRoute.CHANGE_PASSWORD) },
                            avatarRepository = repository,
                        )
                    }
                }
                composable(AccountRoute.EDIT_INFO) {
                    LaunchedEffect(Unit) { model.clearProfileError() }
                    user?.let {
                        EditPersonalInfoScreen(
                            user = it,
                            saving = model.profileSaving,
                            error = model.profileError,
                            onBack = { nav.popBackStack() },
                            onErrorDismiss = model::clearProfileError,
                            onSave = { request ->
                                model.updateProfile(request) {
                                    nav.navigate(AccountRoute.PROFILE_SAVED) {
                                        popUpTo(AccountRoute.EDIT_INFO) { inclusive = true }
                                    }
                                }
                            },
                        )
                    }
                }
                composable(AccountRoute.PROFILE_SAVED) {
                    user?.let { ProfileSavedScreen(it) { nav.popBackStack(AccountRoute.INFO, false) } }
                }
                composable(AccountRoute.CHANGE_PASSWORD) {
                    LaunchedEffect(Unit) { model.clearPasswordError() }
                    ChangePasswordScreen(
                        saving = model.passwordSaving,
                        error = model.passwordError,
                        onBack = { nav.popBackStack() },
                        onErrorDismiss = model::clearPasswordError,
                        onChangePassword = model::changePassword,
                    )
                }
                composable(AccountRoute.NOTIFICATIONS) { NotificationScreen(preferences) { nav.popBackStack() } }
                composable(AccountRoute.HELP) { HelpScreen { nav.popBackStack() } }
                composable(AccountRoute.TAGS) {
                    if (user?.role == "创始人") TagManagementScreen(businessApi) { nav.popBackStack() }
                }
                composable(AppRoute.TASK_CENTER) { TaskCenterScreen(businessApi, ::leaveTaskScreen) }
                composable("task-center/{id}") { entry ->
                    val id = entry.arguments?.getString("id")?.toLongOrNull()
                    if (id != null) TaskCenterScreen(businessApi, ::leaveTaskScreen, id)
                }
                composable("approval-task/{id}") { entry ->
                    val id = entry.arguments?.getString("id")?.toLongOrNull()
                    if (id != null) TaskCenterScreen(businessApi, ::leaveTaskScreen, id, initialApprovalContext = true)
                }
                composable("work-view-task/{id}") { entry ->
                    val id = entry.arguments?.getString("id")?.toLongOrNull()
                    if (id != null) TaskCenterScreen(businessApi, ::leaveTaskScreen, id, forceReadOnly = true)
                }
                composable("task-approvals") { TaskCenterScreen(businessApi, ::leaveTaskScreen, initialApprovalCenter = true) }
            }
        }
    }
}
