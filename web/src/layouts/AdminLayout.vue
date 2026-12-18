<script setup>
import { computed, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { ElMessage } from 'element-plus'
import { adminApi, getApiErrorMessage, unwrapResponse } from '../services/http'
import { getCurrentAdmin, setCurrentAdmin, signOutAdmin } from '../services/adminSession'

const route = useRoute()
const router = useRouter()
const pageTitle = computed(() => route.meta.title ?? '工作台')
const adminName = ref(getCurrentAdmin()?.display_name || getCurrentAdmin()?.username || '系统管理员')
async function loadAdmin() {
  try {
    const response = await adminApi.me()
    const admin = unwrapResponse(response)
    setCurrentAdmin(admin)
    adminName.value = admin.display_name || admin.username || '系统管理员'
  } catch (error) { ElMessage.error(getApiErrorMessage(error)) }
}
function logout() { signOutAdmin(); router.replace('/login') }
onMounted(loadAdmin)
</script>

<template>
  <el-container class="admin-shell">
    <el-aside class="sidebar" width="240px">
      <div class="brand">
        <div class="brand-mark">P</div>
        <div>
          <div class="brand-name">Pandora</div>
          <div class="brand-caption">管理后台</div>
        </div>
      </div>

      <div class="menu-caption">管理</div>
      <el-menu :default-active="route.path" :default-openeds="route.path.startsWith('/system/') ? ['system'] : route.path.startsWith('/crm/') ? ['crm'] : []" router class="side-menu">
        <el-menu-item index="/dashboard">
          <span class="menu-symbol">总</span>
          <span>工作台</span>
        </el-menu-item>
        <el-sub-menu index="organization">
          <template #title>
            <span class="menu-symbol">组</span>
            <span>组织与人员</span>
          </template>
          <el-menu-item index="/organization/departments">部门管理</el-menu-item>
          <el-menu-item index="/organization/teams">团队管理</el-menu-item>
          <el-menu-item index="/organization/users">用户管理</el-menu-item>
          <el-menu-item index="/organization/roles">角色与权限</el-menu-item>
        </el-sub-menu>
        <el-sub-menu index="crm">
          <template #title>
            <span class="menu-symbol">客</span>
            <span>客户</span>
          </template>
          <el-menu-item index="/crm/customers">客户信息查看</el-menu-item>
        </el-sub-menu>
        <el-menu-item index="/company-items">
          <span class="menu-symbol">事</span>
          <span>事件纪</span>
        </el-menu-item>
        <el-sub-menu index="system">
          <template #title>
            <span class="menu-symbol">系</span>
            <span>系统管理</span>
          </template>
          <el-menu-item index="/system/audit-logs">管理员操作记录</el-menu-item>
          <el-menu-item index="/system/app-operation-logs">员工 App 操作记录</el-menu-item>
        </el-sub-menu>
      </el-menu>

      <div class="sidebar-footer">Project Pandora · Web</div>
    </el-aside>

    <el-container class="content-shell">
      <el-header class="topbar" height="68px">
        <div class="breadcrumb">Pandora <span>/</span> {{ pageTitle }}</div>
        <div class="admin-chip">
          <div class="avatar">管</div>
          <span>{{ adminName }}</span>
          <el-button class="logout-button" text @click="logout">退出</el-button>
        </div>
      </el-header>
      <el-main class="page-content">
        <RouterView />
      </el-main>
    </el-container>
  </el-container>
</template>
