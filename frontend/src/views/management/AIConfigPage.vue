<template>
  <div class="ai-config-page app-page app-page__stack">
    <!-- 上方：对话模型 + 向量模型 左右布局 -->
    <div class="top-row app-page__grid">
      <!-- 对话模型 -->
      <BaseSection title="对话模型" description="管理对话 AI 服务端点，同时只能启用一个。校对、问答、写作等均使用当前启用的服务商。" class="top-card">
        <template #actions>
          <el-button type="primary" @click="openAddDialog">
            <el-icon><Plus /></el-icon>
            <span>添加</span>
          </el-button>
        </template>
        <el-table :data="providers" v-loading="providersLoading" stripe empty-text="暂无配置" size="small">
          <el-table-column prop="name" label="名称" width="100" />
          <el-table-column prop="default_model" label="模型" min-width="120" show-overflow-tooltip />
          <el-table-column label="状态" width="90">
            <template #default="{ row }">
              <el-tag v-if="row.is_active" type="success" size="small" effect="dark">使用中</el-tag>
              <el-tag v-else type="info" size="small">停用</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="180" fixed="right">
            <template #default="{ row }">
              <el-button v-if="!row.is_active" link type="primary" size="small" @click="handleActivate(row.id)">启用</el-button>
              <el-button link size="small" @click="handleTest(row)" :loading="row._testing">测试</el-button>
              <el-button link size="small" @click="openEditDialog(row)">编辑</el-button>
              <el-button link type="danger" size="small" @click="handleDeleteProvider(row)" :disabled="row.is_active">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </BaseSection>

      <!-- 向量模型 -->
      <BaseSection v-if="isModuleEnabled('knowledge')" title="向量模型" description="管理向量化服务端点，可以与对话模型使用不同的 API。语义检索、查重、知识库索引均使用此配置。" class="top-card">
        <template #actions>
          <el-button type="primary" @click="openAddEmbDialog">
            <el-icon><Plus /></el-icon>
            <span>添加</span>
          </el-button>
        </template>
        <el-table :data="embProviders" v-loading="embLoading" stripe empty-text="暂无配置" size="small">
          <el-table-column prop="name" label="名称" width="100" />
          <el-table-column prop="model" label="模型" min-width="120" show-overflow-tooltip />
          <el-table-column label="状态" width="90">
            <template #default="{ row }">
              <el-tag v-if="row.is_active" type="success" size="small" effect="dark">使用中</el-tag>
              <el-tag v-else type="info" size="small">停用</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="180" fixed="right">
            <template #default="{ row }">
              <el-button v-if="!row.is_active" link type="primary" size="small" @click="handleActivateEmb(row.id)">启用</el-button>
              <el-button link size="small" @click="handleTestEmb(row)" :loading="row._testing">测试</el-button>
              <el-button link size="small" @click="openEditEmbDialog(row)">编辑</el-button>
              <el-button link type="danger" size="small" @click="handleDeleteEmbProvider(row)" :disabled="row.is_active">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </BaseSection>
    </div>

    <!-- 第二行：校对配置 + 精排模型 左右布局 -->
    <div class="app-page__grid">
      <!-- 校对配置 -->
      <BaseSection v-if="isModuleEnabled('ai')" title="校对配置" description="管理纠错服务端点（macbert4mdcspell_v3），专业模型校对中的错别字检测使用此配置。" class="top-card">
        <template #actions>
          <el-button type="primary" @click="openAddCorrectionDialog">
            <el-icon><Plus /></el-icon>
            <span>添加</span>
          </el-button>
        </template>
        <el-table :data="correctionProviders" v-loading="correctionLoading" stripe empty-text="暂无配置" size="small">
          <el-table-column prop="name" label="名称" width="120" />
          <el-table-column prop="api_base" label="API 地址" min-width="200" show-overflow-tooltip />
          <el-table-column label="状态" width="90">
            <template #default="{ row }">
              <el-tag v-if="row.is_active" type="success" size="small" effect="dark">使用中</el-tag>
              <el-tag v-else type="info" size="small">停用</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="180" fixed="right">
            <template #default="{ row }">
              <el-button v-if="!row.is_active" link type="primary" size="small" @click="handleActivateCorrection(row.id)">启用</el-button>
              <el-button link size="small" @click="handleTestCorrection(row)" :loading="row._testing">测试</el-button>
              <el-button link size="small" @click="openEditCorrectionDialog(row)">编辑</el-button>
              <el-button link type="danger" size="small" @click="handleDeleteCorrectionProvider(row)" :disabled="row.is_active">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </BaseSection>

      <!-- 精排模型 -->
      <BaseSection v-if="isModuleEnabled('knowledge')" title="精排模型" description="管理重排序服务端点，对知识库检索的候选结果二次精排后再排序。未启用时检索自动跳过精排，不影响原有功能。" class="top-card">
        <template #actions>
          <el-button type="primary" @click="openAddRerankDialog">
            <el-icon><Plus /></el-icon>
            <span>添加</span>
          </el-button>
        </template>
        <el-table :data="rerankProviders" v-loading="rerankLoading" stripe empty-text="暂无配置" size="small">
          <el-table-column prop="name" label="名称" width="100" />
          <el-table-column prop="model" label="模型" min-width="140" show-overflow-tooltip />
          <el-table-column label="状态" width="90">
            <template #default="{ row }">
              <el-tag v-if="row.is_active" type="success" size="small" effect="dark">使用中</el-tag>
              <el-tag v-else type="info" size="small">停用</el-tag>
            </template>
          </el-table-column>
          <el-table-column label="操作" width="180" fixed="right">
            <template #default="{ row }">
              <el-button v-if="!row.is_active" link type="primary" size="small" @click="handleActivateRerank(row.id)">启用</el-button>
              <el-button link size="small" @click="handleTestRerank(row)" :loading="row._testing">测试</el-button>
              <el-button link size="small" @click="openEditRerankDialog(row)">编辑</el-button>
              <el-button link type="danger" size="small" @click="handleDeleteRerankProvider(row)" :disabled="row.is_active">删除</el-button>
            </template>
          </el-table-column>
        </el-table>
      </BaseSection>
    </div>

    <!-- 调用参数 -->
    <BaseSection title="调用参数" description="调整当前使用中服务商的超时时间与精排参数，修改保存后立即生效。">
      <template #actions>
        <el-button type="primary" @click="handleSaveParams" :loading="savingParams" :disabled="!activeProvider && !activeEmbProvider && !activeCorrectionProvider && !activeRerankProvider">
          <el-icon><Check /></el-icon>
          <span>保存设置</span>
        </el-button>
      </template>

      <BaseEmptyState v-if="!activeProvider && !activeEmbProvider && !activeCorrectionProvider && !activeRerankProvider" title="暂无启用的服务商" description="请先在上方添加并启用对话模型、向量模型、纠错服务或精排模型" :icon="Cpu" size="sm" />

      <template v-else>
        <div class="param-section">
          <div class="param-section-head">
            <span class="param-section-icon"
              ><el-icon :size="18"><Timer /></el-icon
            ></span>
            <div>
              <div class="param-section-title">超时时间</div>
              <div class="param-section-desc">请求超过此时间未响应将自动中断，网络较慢时可适当调高。</div>
            </div>
          </div>
          <div class="param-grid">
            <div class="param-row">
              <div class="param-info">
                <span class="param-name">对话补全</span>
                <span class="param-hint">文档校对 · 知识问答 · 摘要生成</span>
              </div>
              <div class="param-control">
                <el-input-number v-model="paramsForm.timeout_chat" :min="10" :max="600" :step="10" size="default" controls-position="right" :disabled="!activeProvider" />
                <span class="param-unit">秒</span>
              </div>
            </div>
            <div class="param-row">
              <div class="param-info">
                <span class="param-name">流式生成</span>
                <span class="param-hint">智能写作 · 校对结果流式输出</span>
              </div>
              <div class="param-control">
                <el-input-number v-model="paramsForm.timeout_stream" :min="10" :max="600" :step="10" size="default" controls-position="right" :disabled="!activeProvider" />
                <span class="param-unit">秒</span>
              </div>
            </div>
            <div class="param-row">
              <div class="param-info">
                <span class="param-name">元数据生成</span>
                <span class="param-hint">文章摘要 · 关键词 · 关键句提取</span>
              </div>
              <div class="param-control">
                <el-input-number v-model="paramsForm.timeout_metadata" :min="10" :max="900" :step="30" size="default" controls-position="right" :disabled="!activeProvider" />
                <span class="param-unit">秒</span>
              </div>
            </div>
            <div class="param-row">
              <div class="param-info">
                <span class="param-name">文本向量化</span>
                <span class="param-hint">文章入库 · 语义检索 · 查重比对</span>
              </div>
              <div class="param-control">
                <el-input-number v-model="paramsForm.timeout_embedding" :min="10" :max="600" :step="10" size="default" controls-position="right" :disabled="!activeEmbProvider" />
                <span class="param-unit">秒</span>
              </div>
            </div>
            <div class="param-row">
              <div class="param-info">
                <span class="param-name">纠错校对</span>
                <span class="param-hint">专业模型 · 错别字检测</span>
              </div>
              <div class="param-control">
                <el-input-number v-model="paramsForm.timeout_correction" :min="5" :max="120" :step="5" size="default" controls-position="right" :disabled="!activeCorrectionProvider" />
                <span class="param-unit">秒</span>
              </div>
            </div>
            <div class="param-row">
              <div class="param-info">
                <span class="param-name">精排服务</span>
                <span class="param-hint">知识库检索 · 候选重排序</span>
              </div>
              <div class="param-control">
                <el-input-number v-model="paramsForm.rerank_timeout" :min="5" :max="60" :step="1" size="default" controls-position="right" :disabled="!activeRerankProvider" />
                <span class="param-unit">秒</span>
              </div>
            </div>
          </div>
        </div>

        <!-- 精排参数：候选/返回数量属于检索运行参数，与连接信息分离，在此统一调整 -->
        <div v-if="activeRerankProvider" class="param-section">
          <div class="param-section-head">
            <span class="param-section-icon"
              ><el-icon :size="18"><Combine /></el-icon
            ></span>
            <div>
              <div class="param-section-title">精排参数</div>
              <div class="param-section-desc">控制知识库检索送入精排的候选规模与最终保留条数，文件库检索与 AI 问答共用此配置。</div>
            </div>
          </div>
          <div class="param-grid">
            <div class="param-row">
              <div class="param-info">
                <span class="param-name">候选数量</span>
                <span class="param-hint">送入精排的候选篇数，越大越准也越慢</span>
              </div>
              <div class="param-control">
                <el-input-number v-model="paramsForm.rerank_candidate_n" :min="5" :max="100" :step="5" size="default" controls-position="right" />
                <span class="param-unit">篇</span>
              </div>
            </div>
            <div class="param-row">
              <div class="param-info">
                <span class="param-name">返回数量</span>
                <span class="param-hint">精排后 AI 问答取前 N 篇作为上下文</span>
              </div>
              <div class="param-control">
                <el-input-number v-model="paramsForm.rerank_top_k" :min="1" :max="20" :step="1" size="default" controls-position="right" />
                <span class="param-unit">篇</span>
              </div>
            </div>
          </div>
        </div>

        <div class="scene-params">
          <div class="scene-params__title">生成参数（按场景独立配置）</div>
          <div v-for="scene in SCENES" :key="scene.key" class="scene-params__row">
            <div class="scene-params__name">{{ scene.label }}</div>
            <div class="scene-params__controls">
              <div class="scene-params__control">
                <span class="scene-params__label">温度</span>
                <el-input-number v-model="sceneOverrides[scene.key].temperature" :min="0" :max="2" :step="0.1" :precision="1" size="small" controls-position="right" :disabled="!activeProvider" />
              </div>
              <div class="scene-params__control">
                <span class="scene-params__label">top_p</span>
                <el-input-number v-model="sceneOverrides[scene.key].top_p" :min="0" :max="1" :step="0.1" :precision="1" size="small" controls-position="right" :disabled="!activeProvider" />
              </div>
              <div class="scene-params__control">
                <span class="scene-params__label">上下文</span>
                <el-input-number v-model="sceneOverrides[scene.key].num_ctx" :min="2048" :max="131072" :step="1024" size="small" controls-position="right" :disabled="!activeProvider" />
              </div>
              <div class="scene-params__control">
                <span class="scene-params__label">生成长度</span>
                <el-input-number v-model="sceneOverrides[scene.key].num_predict" :min="256" :max="32768" :step="256" size="small" controls-position="right" :disabled="!activeProvider" />
              </div>
            </div>
          </div>
        </div>
      </template>
    </BaseSection>

    <!-- 检索参数：问答助手与文件库检索共用的召回与阈值 + 问答上下文组装 -->
    <BaseSection v-if="isModuleEnabled('knowledge')" title="检索参数" description="控制问答助手与文件库检索共用的召回方式、相关度阈值，以及 AI 问答的上下文组装，修改保存后立即生效。">
      <template #actions>
        <el-button type="primary" @click="handleSaveKBConfig" :loading="savingKBConfig">
          <el-icon><Check /></el-icon>
          <span>保存设置</span>
        </el-button>
      </template>

      <div class="param-section">
        <div class="param-section-head">
          <span class="param-section-icon"
            ><el-icon :size="18"><Combine /></el-icon
          ></span>
          <div>
            <div class="param-section-title">混合检索</div>
            <div class="param-section-desc">语义向量 + 关键词两路召回后按名次融合，弥补文号、人名等精确字符查询搜不准的问题。问答助手与文件库检索共用此配置；关键词索引依赖文章同步，历史文章需在文件库管理页触发「重建关键词索引」。</div>
          </div>
        </div>
        <div class="param-grid">
          <div class="param-row">
            <div class="param-info">
              <span class="param-name">开启混合检索</span>
              <span class="param-hint">关闭后回退纯语义检索</span>
            </div>
            <div class="param-control">
              <el-switch v-model="kbConfigForm.hybrid_search_enabled" />
            </div>
          </div>
          <div class="param-row">
            <div class="param-info">
              <span class="param-name">关键词召回条数</span>
              <span class="param-hint">关键词路进入融合的候选量</span>
            </div>
            <div class="param-control">
              <el-input-number v-model="kbConfigForm.keyword_top_n" :min="5" :max="100" :step="5" size="default" controls-position="right" />
              <span class="param-unit">条</span>
            </div>
          </div>
          <div class="param-row">
            <div class="param-info">
              <span class="param-name">RRF 融合常数</span>
              <span class="param-hint">业界默认 60，一般无需调整</span>
            </div>
            <div class="param-control">
              <el-input-number v-model="kbConfigForm.rrf_k" :min="1" :max="1000" :step="1" size="default" controls-position="right" />
            </div>
          </div>
          <div class="param-row">
            <div class="param-info">
              <span class="param-name">语义路权重</span>
              <span class="param-hint">主题探索类查询多可适当调高</span>
            </div>
            <div class="param-control">
              <el-input-number v-model="kbConfigForm.rrf_semantic_weight" :min="0" :max="10" :step="0.1" :precision="1" size="default" controls-position="right" />
            </div>
          </div>
          <div class="param-row">
            <div class="param-info">
              <span class="param-name">关键词路权重</span>
              <span class="param-hint">文号、标题等字面查询多可适当调高</span>
            </div>
            <div class="param-control">
              <el-input-number v-model="kbConfigForm.rrf_keyword_weight" :min="0" :max="10" :step="0.1" :precision="1" size="default" controls-position="right" />
            </div>
          </div>
          <div class="param-row">
            <div class="param-info">
              <span class="param-name">时间新鲜度加权</span>
              <span class="param-hint">融合排序后按发布日期给新文章小幅加分</span>
            </div>
            <div class="param-control">
              <el-switch v-model="kbConfigForm.freshness_enabled" />
            </div>
          </div>
          <div class="param-row">
            <div class="param-info">
              <span class="param-name">新鲜度加分上限</span>
              <span class="param-hint">今天发布的文章最多加的分，默认仅够打破平局</span>
            </div>
            <div class="param-control">
              <el-input-number v-model="kbConfigForm.freshness_weight" :min="0" :max="0.2" :step="0.01" :precision="3" size="default" controls-position="right" />
            </div>
          </div>
          <div class="param-row">
            <div class="param-info">
              <span class="param-name">新鲜度半衰期</span>
              <span class="param-hint">文章年龄每过一个半衰期加分衰减一半</span>
            </div>
            <div class="param-control">
              <el-input-number v-model="kbConfigForm.freshness_half_life_days" :min="1" :max="3650" :step="30" size="default" controls-position="right" />
              <span class="param-unit">天</span>
            </div>
          </div>
        </div>
      </div>

      <div class="param-section">
        <div class="param-section-head">
          <span class="param-section-icon"
            ><el-icon :size="18"><TextSearch /></el-icon
          ></span>
          <div>
            <div class="param-section-title">检索阈值</div>
            <div class="param-section-desc">余弦距离 0~2，越小越相似。推荐 0.3~0.7，值越小要求越严格。混合检索开启时，阈值仅约束语义路结果，文号等关键词精确命中不受阈值限制。</div>
          </div>
        </div>
        <div class="param-grid">
          <div class="param-row">
            <div class="param-info">
              <span class="param-name">AI 问答相关度</span>
              <span class="param-hint">知识库问答参考文档的筛选阈值</span>
            </div>
            <div class="param-control">
              <el-input-number v-model="kbConfigForm.chat_similarity_threshold" :min="0" :max="2" :step="0.05" :precision="2" size="default" controls-position="right" />
              <span class="param-unit">距离</span>
            </div>
          </div>
          <div class="param-row">
            <div class="param-info">
              <span class="param-name">AI 问答截断倍率</span>
              <span class="param-hint">第N篇距离 &gt; 第1篇 &times; N 倍时截断</span>
            </div>
            <div class="param-control">
              <el-input-number v-model="kbConfigForm.chat_relative_cutoff" :min="1" :max="20" :step="0.5" :precision="1" size="default" controls-position="right" />
              <span class="param-unit">倍</span>
            </div>
          </div>
          <div class="param-row">
            <div class="param-info">
              <span class="param-name">语义检索相关度</span>
              <span class="param-hint">文件库检索页的相似度筛选阈值</span>
            </div>
            <div class="param-control">
              <el-input-number v-model="kbConfigForm.search_similarity_threshold" :min="0" :max="2" :step="0.05" :precision="2" size="default" controls-position="right" />
              <span class="param-unit">距离</span>
            </div>
          </div>
        </div>
      </div>

      <div class="param-section">
        <div class="param-section-head">
          <span class="param-section-icon"
            ><el-icon :size="18"><BookOpenText /></el-icon
          ></span>
          <div>
            <div class="param-section-title">AI 问答上下文</div>
            <div class="param-section-desc">命中块前后拼接相邻块组成连续上下文，弥补被切断的语义。扩展数设为 0 即关闭，恢复为仅使用命中块。</div>
          </div>
        </div>
        <div class="param-grid">
          <div class="param-row">
            <div class="param-info">
              <span class="param-name">相邻块扩展数</span>
              <span class="param-hint">命中块前后各拼接的块数，0 为关闭</span>
            </div>
            <div class="param-control">
              <el-input-number v-model="kbConfigForm.chat_context_expand" :min="0" :max="5" :step="1" size="default" controls-position="right" />
              <span class="param-unit">块</span>
            </div>
          </div>
          <div class="param-row">
            <div class="param-info">
              <span class="param-name">单篇上下文预算</span>
              <span class="param-hint">超出预算时优先保留最相关窗口</span>
            </div>
            <div class="param-control">
              <el-input-number v-model="kbConfigForm.chat_context_max_chars" :min="500" :max="50000" :step="500" size="default" controls-position="right" />
              <span class="param-unit">字</span>
            </div>
          </div>
        </div>
      </div>
    </BaseSection>

    <!-- 知识库运行参数：后台批量任务与向量同步的运维配置 -->
    <BaseSection v-if="isModuleEnabled('knowledge')" title="知识库运行参数" description="控制知识库后台批量任务（AI 分类、元数据生成、向量同步）的定时同步与并发请求数，修改保存后立即生效。">
      <template #actions>
        <el-button type="primary" @click="handleSaveKBConfig" :loading="savingKBConfig">
          <el-icon><Check /></el-icon>
          <span>保存设置</span>
        </el-button>
      </template>

      <div class="param-section">
        <div class="param-section-head">
          <span class="param-section-icon"
            ><el-icon :size="18"><Timer /></el-icon
          ></span>
          <div>
            <div class="param-section-title">自动同步</div>
            <div class="param-section-desc">开启后系统每 5 分钟自动同步待同步文章到向量库；关闭不影响手动批量同步和强制全量同步。</div>
          </div>
        </div>
        <div class="param-grid">
          <div class="param-row">
            <div class="param-info">
              <span class="param-name">定时自动同步</span>
              <span class="param-hint">关闭后需手动触发同步</span>
            </div>
            <div class="param-control">
              <el-switch v-model="kbConfigForm.auto_sync_enabled" />
            </div>
          </div>
        </div>
      </div>

      <div class="param-section">
        <div class="param-section-head">
          <span class="param-section-icon"
            ><el-icon :size="18"><Settings2 /></el-icon
          ></span>
          <div>
            <div class="param-section-title">并发控制</div>
            <div class="param-section-desc">限制各类 AI 操作的并发请求数，避免压垮 AI 服务。导入和批量操作共用同一配置。</div>
          </div>
        </div>
        <div class="param-grid">
          <div class="param-row">
            <div class="param-info">
              <span class="param-name">AI 分析分类</span>
              <span class="param-hint">导入分类 · 批量重分类</span>
            </div>
            <div class="param-control">
              <el-input-number v-model="kbConfigForm.classify_concurrency" :min="1" :max="20" :step="1" size="default" controls-position="right" />
              <span class="param-unit">个</span>
            </div>
          </div>
          <div class="param-row">
            <div class="param-info">
              <span class="param-name">AI 元数据生成</span>
              <span class="param-hint">摘要 · 关键词 · 关键句提取</span>
            </div>
            <div class="param-control">
              <el-input-number v-model="kbConfigForm.metadata_concurrency" :min="1" :max="20" :step="1" size="default" controls-position="right" />
              <span class="param-unit">个</span>
            </div>
          </div>
          <div class="param-row">
            <div class="param-info">
              <span class="param-name">ChromaDB 同步</span>
              <span class="param-hint">向量入库 · 全量同步</span>
            </div>
            <div class="param-control">
              <el-input-number v-model="kbConfigForm.sync_concurrency" :min="1" :max="20" :step="1" size="default" controls-position="right" />
              <span class="param-unit">个</span>
            </div>
          </div>
        </div>
      </div>
    </BaseSection>

    <!-- 服务商 添加/编辑弹窗（对话/向量/纠错三合一，按 providerDialogKind 渲染差异字段） -->
    <el-dialog v-model="providerDialogVisible" :title="dialogTitle" width="520px" destroy-on-close>
      <el-form label-position="top">
        <el-form-item label="名称" required>
          <el-input v-model="providerForm.name" :placeholder="dialogNamePlaceholder" />
        </el-form-item>
        <el-form-item label="API 地址" required>
          <el-input v-model="providerForm.api_base" :placeholder="dialogBasePlaceholder" />
        </el-form-item>
        <template v-if="providerDialogKind !== 'correction'">
          <el-form-item label="API Key">
            <el-input v-model="providerForm.api_key" type="password" show-password :placeholder="providerDialogKind === 'chat' ? '留空则无需认证；无需修改请保持脱敏值不变' : '留空则无需认证'" />
          </el-form-item>
          <el-form-item :label="providerDialogKind === 'chat' ? '对话模型' : providerDialogKind === 'rerank' ? '精排模型' : '向量模型'" required>
            <div class="model-input-row">
              <el-select v-model="providerForm.model" filterable allow-create default-first-option :placeholder="providerDialogKind === 'rerank' ? '输入精排模型名称' : '选择或输入模型名称'" style="flex: 1">
                <el-option v-for="m in availableModels" :key="m.id" :label="m.id" :value="m.id" />
              </el-select>
              <!-- 精排走网关通用 /models 列表，与对话/向量一致 -->
              <el-button @click="handleFetchDialogModels" :loading="fetchingModels">获取模型</el-button>
            </div>
          </el-form-item>
          <el-form-item v-if="!editingDialogId" label="设为当前使用">
            <el-switch v-model="providerForm.is_active" />
          </el-form-item>
        </template>
        <!-- 精排参数（超时/候选/返回）统一在下方「调用参数」区维护，弹窗只管连接信息 -->
      </el-form>
      <template #footer>
        <el-button @click="providerDialogVisible = false">取消</el-button>
        <el-button type="primary" @click="handleSaveDialog" :loading="savingDialog">保存</el-button>
      </template>
    </el-dialog>
  </div>
</template>

<script setup lang="ts">
import { ref, reactive, computed, onMounted } from 'vue'
import { ElMessage, ElMessageBox } from 'element-plus'
import { Plus, Cpu, Check } from '@element-plus/icons-vue'
import { Timer, Settings2, TextSearch, BookOpenText, Combine } from 'lucide-vue-next'
import BaseEmptyState from '../../components/base/BaseEmptyState.vue'
import BaseSection from '../../components/base/BaseSection.vue'
import { isModuleEnabled } from '../../config/modules'
import {
  listProviders,
  createProvider,
  updateProvider,
  deleteProvider,
  activateProvider,
  testProviderConnection,
  fetchProviderModels,
  listEmbProviders,
  createEmbProvider,
  updateEmbProvider,
  deleteEmbProvider,
  activateEmbProvider,
  testEmbProviderConnection,
  fetchEmbProviderModels,
  listCorrectionProviders,
  createCorrectionProvider,
  updateCorrectionProvider,
  deleteCorrectionProvider,
  activateCorrectionProvider,
  testCorrectionProviderConnection,
  listRerankProviders,
  createRerankProvider,
  updateRerankProvider,
  deleteRerankProvider,
  activateRerankProvider,
  testRerankProviderConnection,
  fetchRerankProviderModels,
  type AIProvider,
  type EmbeddingProvider,
  type CorrectionProvider,
  type RerankProvider,
  type ModelItem,
} from '../../api/modules/aiProvider'
import { getKBConfig, updateKBConfig } from '../../api/modules/systemConfig'
import { getApiErrorMessage } from '../../api/request'

// ---- Chat Provider State ----
const providers = ref<(AIProvider & { _testing?: boolean })[]>([])
const providersLoading = ref(false)
const savingProvider = ref(false)
const availableModels = ref<ModelItem[]>([])

// ---- Provider Dialog（对话/向量/纠错/精排四合一）----
type ProviderDialogKind = 'chat' | 'emb' | 'correction' | 'rerank'
const providerDialogVisible = ref(false)
const providerDialogKind = ref<ProviderDialogKind>('chat')
const fetchingModels = ref(false)
const editingProviderId = ref('')

const providerForm = reactive({
  name: '',
  api_base: '',
  api_key: '',
  /** chat 提交为 default_model，emb/rerank 提交为 model，correction 不用 */
  model: '',
  is_active: false,
})

const dialogTitle = computed(() => {
  const kindLabel = { chat: '对话服务商', emb: '向量服务商', correction: '纠错服务商', rerank: '精排服务商' }[providerDialogKind.value]
  return `${editingDialogId.value ? '编辑' : '添加'}${kindLabel}`
})
const editingDialogId = computed(() => ({ chat: editingProviderId.value, emb: editingEmbId.value, correction: editingCorrectionId.value, rerank: editingRerankId.value })[providerDialogKind.value])
const savingDialog = computed(() => ({ chat: savingProvider.value, emb: savingEmbProvider.value, correction: savingCorrectionProvider.value, rerank: savingRerankProvider.value })[providerDialogKind.value])
const dialogNamePlaceholder = computed(() => ({ chat: '如：本地 Ollama、DeepSeek 中转', emb: '如：本地 Ollama、远程 Embedding API', correction: '如：本地纠错服务', rerank: '如：本地 Xinference' })[providerDialogKind.value])
const dialogBasePlaceholder = computed(
  () =>
    ({
      chat: '如 https://open.bigmodel.cn/api/paas/v4，填到版本号为止（勿含 /chat/completions）',
      emb: '如 https://open.bigmodel.cn/api/paas/v4，填到版本号为止（勿含 /embeddings）',
      correction: 'http://127.0.0.1:8000',
      rerank: '如 http://host:port/v1，填到版本号为止（填完整 /v1/rerank 也可）',
    })[providerDialogKind.value],
)

/** 按弹窗类别重置共享表单（defaultModel：emb 新建默认 bge-m3:latest，rerank 新建默认 bge-reranker-v2-m3） */
function resetProviderForm(defaultModel = '') {
  providerForm.name = ''
  providerForm.api_base = ''
  providerForm.api_key = ''
  providerForm.model = defaultModel
  providerForm.is_active = false
}

// ---- Embedding Provider State ----
const embProviders = ref<(EmbeddingProvider & { _testing?: boolean })[]>([])
const embLoading = ref(false)
const editingEmbId = ref('')
const savingEmbProvider = ref(false)

// ---- Correction Provider State ----
const correctionProviders = ref<(CorrectionProvider & { _testing?: boolean })[]>([])
const correctionLoading = ref(false)
const editingCorrectionId = ref('')
const savingCorrectionProvider = ref(false)

// ---- Rerank Provider State ----
const rerankProviders = ref<(RerankProvider & { _testing?: boolean })[]>([])
const rerankLoading = ref(false)
const editingRerankId = ref('')
const savingRerankProvider = ref(false)

// ---- Params State ----
const savingParams = ref(false)
const paramsForm = reactive({
  timeout_chat: 120,
  timeout_stream: 180,
  timeout_metadata: 300,
  timeout_embedding: 120,
  timeout_correction: 30,
  rerank_timeout: 10,
  rerank_candidate_n: 40,
  rerank_top_k: 5,
})

// 按场景独立的生成参数（每组完整 4 参数，无全局继承）
const SCENES = [
  { key: 'generation', label: 'AI 写作' },
  { key: 'proofread', label: '文档校对' },
  { key: 'chat', label: '问答聊天' },
  { key: 'rewrite', label: '改写续写' },
] as const
const PARAM_KEYS = ['temperature', 'top_p', 'num_ctx', 'num_predict'] as const
const SCENE_DEFAULTS: Record<string, Record<string, number>> = {
  generation: { temperature: 0.1, top_p: 0.3, num_ctx: 32768, num_predict: 8192 },
  proofread: { temperature: 0.1, top_p: 0.3, num_ctx: 32768, num_predict: 4096 },
  chat: { temperature: 0.5, top_p: 0.8, num_ctx: 16384, num_predict: 2048 },
  rewrite: { temperature: 0.3, top_p: 0.7, num_ctx: 8192, num_predict: 2048 },
}
function cloneDefaults(): Record<string, Record<string, number>> {
  const out: Record<string, Record<string, number>> = {}
  for (const s of SCENES) out[s.key] = { ...SCENE_DEFAULTS[s.key] }
  return out
}
const sceneOverrides = reactive<Record<string, Record<string, number | undefined>>>(cloneDefaults())
function buildSceneOverrides(): Record<string, Record<string, number>> {
  const out: Record<string, Record<string, number>> = {}
  for (const s of SCENES) {
    const o: Record<string, number> = {}
    for (const k of PARAM_KEYS) {
      const v = sceneOverrides[s.key][k]
      if (v !== undefined && v !== null && !Number.isNaN(v)) o[k] = v
    }
    if (Object.keys(o).length) out[s.key] = o
  }
  return out
}

const activeProvider = computed(() => providers.value.find(p => p.is_active))
const activeEmbProvider = computed(() => embProviders.value.find(p => p.is_active))
const activeCorrectionProvider = computed(() => correctionProviders.value.find(p => p.is_active))
const activeRerankProvider = computed(() => rerankProviders.value.find(p => p.is_active))

// ---- Load ----
async function loadProviders() {
  providersLoading.value = true
  try {
    const res = await listProviders()
    providers.value = res.data
    syncParamsForm()
  } catch {
    ElMessage.error('加载服务商失败')
  } finally {
    providersLoading.value = false
  }
}

async function loadEmbProviders() {
  embLoading.value = true
  try {
    const res = await listEmbProviders()
    embProviders.value = res.data
    syncParamsForm()
  } catch {
    ElMessage.error('加载向量服务商失败')
  } finally {
    embLoading.value = false
  }
}

async function loadCorrectionProviders() {
  correctionLoading.value = true
  try {
    const res = await listCorrectionProviders()
    correctionProviders.value = res.data
    syncParamsForm()
  } catch {
    ElMessage.error('加载纠错服务商失败')
  } finally {
    correctionLoading.value = false
  }
}

async function loadRerankProviders() {
  rerankLoading.value = true
  try {
    const res = await listRerankProviders()
    rerankProviders.value = res.data
    syncParamsForm()
  } catch {
    ElMessage.error('加载精排服务商失败')
  } finally {
    rerankLoading.value = false
  }
}

function syncParamsForm() {
  const p = activeProvider.value
  if (p) {
    paramsForm.timeout_chat = p.timeout_chat
    paramsForm.timeout_stream = p.timeout_stream
    paramsForm.timeout_metadata = p.timeout_metadata
    const _so = p.scene_overrides || {}
    for (const _s of SCENES) {
      const _o = _so[_s.key] || {}
      for (const _k of PARAM_KEYS) {
        sceneOverrides[_s.key][_k] = _o[_k] ?? SCENE_DEFAULTS[_s.key][_k]
      }
    }
  }
  const e = activeEmbProvider.value
  if (e) {
    paramsForm.timeout_embedding = e.timeout
  }
  const c = activeCorrectionProvider.value
  if (c) {
    paramsForm.timeout_correction = c.timeout
  }
  // 精排参数随启用中的服务商回显（未启用保留默认值）
  const r = activeRerankProvider.value
  if (r) {
    paramsForm.rerank_timeout = r.timeout
    paramsForm.rerank_candidate_n = r.candidate_n
    paramsForm.rerank_top_k = r.top_k
  }
}

// ---- Chat Provider CRUD ----
function openAddDialog() {
  providerDialogKind.value = 'chat'
  editingProviderId.value = ''
  resetProviderForm()
  availableModels.value = []
  providerDialogVisible.value = true
}

function openEditDialog(row: AIProvider) {
  providerDialogKind.value = 'chat'
  editingProviderId.value = row.id
  providerForm.name = row.name
  providerForm.api_base = row.api_base
  // 回显脱敏 key：用户不动它就原样提交，后端识别掩码值不会覆盖库中真实 key
  providerForm.api_key = row.api_key
  providerForm.model = row.default_model
  availableModels.value = []
  providerDialogVisible.value = true
  fetchProviderModels(row.id)
    .then(res => {
      availableModels.value = res.data
    })
    .catch(() => {})
}

async function handleSaveProvider() {
  if (!providerForm.name || !providerForm.api_base || !providerForm.model) {
    ElMessage.warning('请填写名称、API 地址和对话模型')
    return
  }
  savingProvider.value = true
  try {
    if (editingProviderId.value) {
      const data: Record<string, string> = {
        name: providerForm.name,
        api_base: providerForm.api_base,
        default_model: providerForm.model,
      }
      if (providerForm.api_key) data.api_key = providerForm.api_key
      await updateProvider(editingProviderId.value, data)
    } else {
      await createProvider({
        name: providerForm.name,
        api_base: providerForm.api_base,
        api_key: providerForm.api_key || undefined,
        default_model: providerForm.model,
        is_active: providerForm.is_active,
      })
    }
    ElMessage.success('保存成功')
    providerDialogVisible.value = false
    await loadProviders()
  } catch {
    ElMessage.error('保存失败')
  } finally {
    savingProvider.value = false
  }
}

async function handleActivate(id: string) {
  try {
    await activateProvider(id)
    providers.value.forEach(p => (p.is_active = p.id === id))
    syncParamsForm()
    ElMessage.success('已切换')
  } catch {
    ElMessage.error('切换失败')
  }
}

async function handleTest(row: AIProvider & { _testing?: boolean }) {
  row._testing = true
  try {
    const res = await testProviderConnection(row.id)
    ElMessage.success(`连接成功，发现 ${res.data.models_count} 个模型`)
  } catch {
    ElMessage.error('连接失败')
  } finally {
    row._testing = false
  }
}

/** 弹窗「获取模型」：chat 与 emb 共用（先把表单落库再拉模型，确保用表单里最新的 api_base） */
async function handleFetchDialogModels() {
  const kind = providerDialogKind.value
  if (!providerForm.api_base) {
    ElMessage.warning('请先填写 API 地址')
    return
  }
  fetchingModels.value = true
  try {
    if (kind === 'chat') {
      if (editingProviderId.value) {
        const data: Record<string, string> = {
          name: providerForm.name,
          api_base: providerForm.api_base,
          default_model: providerForm.model,
        }
        if (providerForm.api_key) data.api_key = providerForm.api_key
        await updateProvider(editingProviderId.value, data)
        await loadProviders()
      } else {
        const res = await createProvider({
          name: providerForm.name || '临时服务商',
          api_base: providerForm.api_base,
          api_key: providerForm.api_key || undefined,
          default_model: providerForm.model || 'unknown',
          is_active: false,
        })
        editingProviderId.value = res.data.id
        await loadProviders()
      }
      const res = await fetchProviderModels(editingProviderId.value)
      availableModels.value = res.data
    } else if (kind === 'emb') {
      if (editingEmbId.value) {
        const data: Record<string, string> = {
          name: providerForm.name,
          api_base: providerForm.api_base,
          model: providerForm.model,
        }
        if (providerForm.api_key) data.api_key = providerForm.api_key
        await updateEmbProvider(editingEmbId.value, data)
        await loadEmbProviders()
      } else {
        const res = await createEmbProvider({
          name: providerForm.name || '临时向量服务商',
          api_base: providerForm.api_base,
          api_key: providerForm.api_key || undefined,
          model: providerForm.model || 'unknown',
          is_active: false,
        })
        editingEmbId.value = res.data.id
        await loadEmbProviders()
      }
      const res = await fetchEmbProviderModels(editingEmbId.value)
      availableModels.value = res.data
    } else if (kind === 'rerank') {
      if (editingRerankId.value) {
        const data: Record<string, string> = {
          name: providerForm.name,
          api_base: providerForm.api_base,
          model: providerForm.model,
        }
        if (providerForm.api_key) data.api_key = providerForm.api_key
        await updateRerankProvider(editingRerankId.value, data)
        await loadRerankProviders()
      } else {
        const res = await createRerankProvider({
          name: providerForm.name || '临时精排服务商',
          api_base: providerForm.api_base,
          api_key: providerForm.api_key || undefined,
          model: providerForm.model || 'unknown',
          is_active: false,
        })
        editingRerankId.value = res.data.id
        await loadRerankProviders()
      }
      const res = await fetchRerankProviderModels(editingRerankId.value)
      availableModels.value = res.data
    }
    if (availableModels.value.length === 0) ElMessage.warning('未发现模型')
    else ElMessage.success(`发现 ${availableModels.value.length} 个模型`)
  } catch (e: any) {
    ElMessage.error(getApiErrorMessage(e, '获取模型列表失败'))
  } finally {
    fetchingModels.value = false
  }
}

async function handleDeleteProvider(row: AIProvider) {
  if (row.is_active) {
    ElMessage.warning('不能删除当前使用的服务商')
    return
  }
  try {
    await ElMessageBox.confirm(`确定删除「${row.name}」？`, '确认', { type: 'warning' })
    await deleteProvider(row.id)
    ElMessage.success('已删除')
    await loadProviders()
  } catch {
    /* cancelled */
  }
}

// ---- Embedding Provider CRUD ----
function openAddEmbDialog() {
  providerDialogKind.value = 'emb'
  editingEmbId.value = ''
  resetProviderForm('bge-m3:latest')
  availableModels.value = []
  providerDialogVisible.value = true
}

function openEditEmbDialog(row: EmbeddingProvider) {
  providerDialogKind.value = 'emb'
  editingEmbId.value = row.id
  providerForm.name = row.name
  providerForm.api_base = row.api_base
  // 回显脱敏 key：用户不动它就原样提交，后端识别掩码值不会覆盖库中真实 key
  providerForm.api_key = row.api_key
  providerForm.model = row.model
  availableModels.value = []
  providerDialogVisible.value = true
  fetchEmbProviderModels(row.id)
    .then(res => {
      availableModels.value = res.data
    })
    .catch(() => {})
}

async function handleSaveEmbProvider() {
  if (!providerForm.name || !providerForm.api_base || !providerForm.model) {
    ElMessage.warning('请填写名称、API 地址和向量模型')
    return
  }
  savingEmbProvider.value = true
  try {
    if (editingEmbId.value) {
      const data: Record<string, string> = {
        name: providerForm.name,
        api_base: providerForm.api_base,
        model: providerForm.model,
      }
      if (providerForm.api_key) data.api_key = providerForm.api_key
      await updateEmbProvider(editingEmbId.value, data)
    } else {
      await createEmbProvider({
        name: providerForm.name,
        api_base: providerForm.api_base,
        api_key: providerForm.api_key || undefined,
        model: providerForm.model,
        is_active: providerForm.is_active,
      })
    }
    ElMessage.success('保存成功')
    providerDialogVisible.value = false
    await loadEmbProviders()
  } catch {
    ElMessage.error('保存失败')
  } finally {
    savingEmbProvider.value = false
  }
}

async function handleActivateEmb(id: string) {
  try {
    await activateEmbProvider(id)
    embProviders.value.forEach(p => (p.is_active = p.id === id))
    syncParamsForm()
    ElMessage.success('已切换')
  } catch (err: any) {
    // 409 = 维度检测警告（新模型维度与现有索引不一致）：弹确认框让用户知情，
    // 确认后带 force 强制激活（需配合知识库管理的强制全量同步重建索引）
    if (err?.response?.status === 409) {
      const detail = err?.response?.data?.detail
      if (detail && typeof detail === 'string') {
        try {
          await ElMessageBox.confirm(detail, '向量维度不一致', {
            confirmButtonText: '仍要激活',
            cancelButtonText: '取消',
            type: 'warning',
          })
        } catch {
          return // 用户取消，保持原激活状态
        }
        await doActivateEmb(id, true)
        return
      }
    }
    ElMessage.error('切换失败')
  }
}

/** 实际执行激活请求：force=true 跳过维度检测（用户已在确认框知情） */
async function doActivateEmb(id: string, force: boolean) {
  try {
    await activateEmbProvider(id, force)
    embProviders.value.forEach(p => (p.is_active = p.id === id))
    syncParamsForm()
    ElMessage.success('已切换')
  } catch {
    ElMessage.error('切换失败')
  }
}

async function handleTestEmb(row: EmbeddingProvider & { _testing?: boolean }) {
  row._testing = true
  try {
    const res = await testEmbProviderConnection(row.id)
    ElMessage.success(`连接成功，向量维度 ${res.data.dimensions}`)
  } catch {
    ElMessage.error('连接失败')
  } finally {
    row._testing = false
  }
}

async function handleDeleteEmbProvider(row: EmbeddingProvider) {
  if (row.is_active) {
    ElMessage.warning('不能删除当前使用的向量服务商')
    return
  }
  try {
    await ElMessageBox.confirm(`确定删除「${row.name}」？`, '确认', { type: 'warning' })
    await deleteEmbProvider(row.id)
    ElMessage.success('已删除')
    await loadEmbProviders()
  } catch {
    /* cancelled */
  }
}

// ---- Correction Provider CRUD ----
function openAddCorrectionDialog() {
  providerDialogKind.value = 'correction'
  editingCorrectionId.value = ''
  resetProviderForm()
  providerDialogVisible.value = true
}

function openEditCorrectionDialog(row: CorrectionProvider) {
  providerDialogKind.value = 'correction'
  editingCorrectionId.value = row.id
  providerForm.name = row.name
  providerForm.api_base = row.api_base
  providerDialogVisible.value = true
}

/** 弹窗保存分发：按类别走各自的保存流程 */
function handleSaveDialog() {
  if (providerDialogKind.value === 'chat') return handleSaveProvider()
  if (providerDialogKind.value === 'emb') return handleSaveEmbProvider()
  if (providerDialogKind.value === 'rerank') return handleSaveRerankProvider()
  return handleSaveCorrectionProvider()
}

async function handleSaveCorrectionProvider() {
  if (!providerForm.name || !providerForm.api_base) {
    ElMessage.warning('请填写名称和 API 地址')
    return
  }
  savingCorrectionProvider.value = true
  try {
    if (editingCorrectionId.value) {
      await updateCorrectionProvider(editingCorrectionId.value, {
        name: providerForm.name,
        api_base: providerForm.api_base,
      })
    } else {
      await createCorrectionProvider({
        name: providerForm.name,
        api_base: providerForm.api_base,
      })
    }
    ElMessage.success('保存成功')
    providerDialogVisible.value = false
    await loadCorrectionProviders()
  } catch {
    ElMessage.error('保存失败')
  } finally {
    savingCorrectionProvider.value = false
  }
}

async function handleActivateCorrection(id: string) {
  try {
    await activateCorrectionProvider(id)
    correctionProviders.value.forEach(p => (p.is_active = p.id === id))
    syncParamsForm()
    ElMessage.success('已切换')
  } catch {
    ElMessage.error('切换失败')
  }
}

async function handleTestCorrection(row: CorrectionProvider & { _testing?: boolean }) {
  row._testing = true
  try {
    const res = await testCorrectionProviderConnection(row.id)
    ElMessage.success(`连接成功，模型 ${res.data.model_id}，已加载: ${res.data.loaded ? '是' : '否'}`)
  } catch {
    ElMessage.error('连接失败')
  } finally {
    row._testing = false
  }
}

async function handleDeleteCorrectionProvider(row: CorrectionProvider) {
  if (row.is_active) {
    ElMessage.warning('不能删除当前使用的纠错服务商')
    return
  }
  try {
    await ElMessageBox.confirm(`确定删除「${row.name}」？`, '确认', { type: 'warning' })
    await deleteCorrectionProvider(row.id)
    ElMessage.success('已删除')
    await loadCorrectionProviders()
  } catch {
    /* cancelled */
  }
}

// ---- Rerank Provider CRUD ----
function openAddRerankDialog() {
  providerDialogKind.value = 'rerank'
  editingRerankId.value = ''
  resetProviderForm('bge-reranker-v2-m3')
  availableModels.value = []
  providerDialogVisible.value = true
}

function openEditRerankDialog(row: RerankProvider) {
  providerDialogKind.value = 'rerank'
  editingRerankId.value = row.id
  providerForm.name = row.name
  providerForm.api_base = row.api_base
  // 回显脱敏 key：用户不动它就原样提交，后端识别掩码值不会覆盖库中真实 key
  providerForm.api_key = row.api_key
  providerForm.model = row.model
  availableModels.value = []
  providerDialogVisible.value = true
}

async function handleSaveRerankProvider() {
  if (!providerForm.name || !providerForm.api_base || !providerForm.model) {
    ElMessage.warning('请填写名称、API 地址和精排模型')
    return
  }
  savingRerankProvider.value = true
  try {
    if (editingRerankId.value) {
      const data: Record<string, string> = {
        name: providerForm.name,
        api_base: providerForm.api_base,
        model: providerForm.model,
      }
      if (providerForm.api_key) data.api_key = providerForm.api_key
      await updateRerankProvider(editingRerankId.value, data)
    } else {
      await createRerankProvider({
        name: providerForm.name,
        api_base: providerForm.api_base,
        api_key: providerForm.api_key || undefined,
        model: providerForm.model,
        is_active: providerForm.is_active,
      })
    }
    ElMessage.success('保存成功')
    providerDialogVisible.value = false
    await loadRerankProviders()
  } catch {
    ElMessage.error('保存失败')
  } finally {
    savingRerankProvider.value = false
  }
}

async function handleActivateRerank(id: string) {
  try {
    await activateRerankProvider(id)
    rerankProviders.value.forEach(p => (p.is_active = p.id === id))
    ElMessage.success('已切换')
  } catch {
    ElMessage.error('切换失败')
  }
}

async function handleTestRerank(row: RerankProvider & { _testing?: boolean }) {
  row._testing = true
  try {
    const res = await testRerankProviderConnection(row.id)
    ElMessage.success(`连接成功，返回 ${res.data.results_count} 条打分结果`)
  } catch {
    ElMessage.error('连接失败')
  } finally {
    row._testing = false
  }
}

async function handleDeleteRerankProvider(row: RerankProvider) {
  if (row.is_active) {
    ElMessage.warning('不能删除当前使用的精排服务商')
    return
  }
  try {
    await ElMessageBox.confirm(`确定删除「${row.name}」？`, '确认', { type: 'warning' })
    await deleteRerankProvider(row.id)
    ElMessage.success('已删除')
    await loadRerankProviders()
  } catch {
    /* cancelled */
  }
}

// ---- KB Config State ----
const savingKBConfig = ref(false)
const kbConfigForm = reactive({
  classify_concurrency: 5,
  metadata_concurrency: 3,
  sync_concurrency: 5,
  chat_similarity_threshold: 0.35,
  chat_relative_cutoff: 3.0,
  search_similarity_threshold: 0.4,
  auto_sync_enabled: false,
  chat_context_expand: 1,
  chat_context_max_chars: 3000,
  hybrid_search_enabled: true,
  keyword_top_n: 30,
  rrf_k: 60,
  rrf_semantic_weight: 1.0,
  rrf_keyword_weight: 1.0,
  freshness_enabled: false,
  freshness_weight: 0.02,
  freshness_half_life_days: 365,
})

async function loadKBConfig() {
  try {
    const res = await getKBConfig()
    const cfg = res.data
    kbConfigForm.classify_concurrency = cfg.classify_concurrency
    kbConfigForm.metadata_concurrency = cfg.metadata_concurrency
    kbConfigForm.sync_concurrency = cfg.sync_concurrency
    kbConfigForm.chat_similarity_threshold = cfg.chat_similarity_threshold
    kbConfigForm.chat_relative_cutoff = cfg.chat_relative_cutoff
    kbConfigForm.search_similarity_threshold = cfg.search_similarity_threshold
    kbConfigForm.auto_sync_enabled = cfg.auto_sync_enabled
    kbConfigForm.chat_context_expand = cfg.chat_context_expand
    kbConfigForm.chat_context_max_chars = cfg.chat_context_max_chars
    kbConfigForm.hybrid_search_enabled = cfg.hybrid_search_enabled
    kbConfigForm.keyword_top_n = cfg.keyword_top_n
    kbConfigForm.rrf_k = cfg.rrf_k
    kbConfigForm.rrf_semantic_weight = cfg.rrf_semantic_weight
    kbConfigForm.rrf_keyword_weight = cfg.rrf_keyword_weight
    kbConfigForm.freshness_enabled = cfg.freshness_enabled
    kbConfigForm.freshness_weight = cfg.freshness_weight
    kbConfigForm.freshness_half_life_days = cfg.freshness_half_life_days
  } catch {
    // 加载失败时保留默认值
  }
}

async function handleSaveKBConfig() {
  savingKBConfig.value = true
  try {
    await updateKBConfig({ ...kbConfigForm })
    ElMessage.success('知识库参数已保存，立即生效')
    await loadKBConfig()
  } catch {
    ElMessage.error('保存失败')
  } finally {
    savingKBConfig.value = false
  }
}

// ---- Save Params ----
async function handleSaveParams() {
  savingParams.value = true
  try {
    const promises: Promise<unknown>[] = []
    if (activeProvider.value) {
      promises.push(
        updateProvider(activeProvider.value.id, {
          timeout_chat: paramsForm.timeout_chat,
          timeout_stream: paramsForm.timeout_stream,
          timeout_metadata: paramsForm.timeout_metadata,
          scene_overrides: buildSceneOverrides(),
        }),
      )
    }
    if (activeEmbProvider.value) {
      promises.push(
        updateEmbProvider(activeEmbProvider.value.id, {
          timeout: paramsForm.timeout_embedding,
        }),
      )
    }
    if (activeCorrectionProvider.value) {
      promises.push(
        updateCorrectionProvider(activeCorrectionProvider.value.id, {
          timeout: paramsForm.timeout_correction,
        }),
      )
    }
    // 精排参数（超时/候选/返回）写回当前启用的精排服务商
    if (activeRerankProvider.value) {
      promises.push(
        updateRerankProvider(activeRerankProvider.value.id, {
          timeout: paramsForm.rerank_timeout,
          candidate_n: paramsForm.rerank_candidate_n,
          top_k: paramsForm.rerank_top_k,
        }),
      )
    }
    await Promise.all(promises)
    ElMessage.success('参数设置已保存，立即生效')
    await Promise.all([loadProviders(), loadEmbProviders(), loadCorrectionProviders(), loadRerankProviders()])
  } catch {
    ElMessage.error('保存失败')
  } finally {
    savingParams.value = false
  }
}

onMounted(() => {
  loadProviders()
  loadEmbProviders()
  loadCorrectionProviders()
  loadRerankProviders()
  loadKBConfig()
})
</script>

<style scoped>
/* 描述文案较长，放开 BaseSection 默认 72ch 宽度限制，容器自身会约束实际行宽 */
:deep(.base-section__description) {
  max-width: none;
}

.top-card {
  min-width: 0;
}

.model-input-row {
  display: flex;
  width: 100%;
}
.model-input-row > * + * {
  margin-left: var(--space-2);
}
.model-input-row .el-input {
  flex: 1;
}

/* ---- Param Sections ---- */
.param-section {
  margin-top: var(--space-5);
}
.param-section:first-child {
  margin-top: 0;
}

.param-section-head {
  display: flex;
  margin-bottom: var(--space-3);
}

.param-section-head > * + * {
  margin-left: var(--space-2);
}

.param-section-icon {
  font-size: 18px;
  line-height: 1.4;
  flex-shrink: 0;
}

.param-section-title {
  font-size: 15px;
  font-weight: 600;
  color: var(--color-text-primary);
}

.param-section-desc {
  font-size: 13px;
  color: var(--color-text-secondary);
  line-height: 1.4;
}

.param-grid {
  display: grid;
  grid-template-columns: repeat(2, 1fr);
}

.param-grid > *:nth-child(n + 3) {
  margin-top: var(--space-3);
}

.param-grid > *:nth-child(even) {
  margin-left: var(--space-3);
}

.param-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  padding: var(--space-3) var(--space-4);
  background: var(--color-bg);
  border-radius: var(--radius-md);
}

.param-row > * + * {
  margin-left: var(--space-3);
}

.param-info {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.param-info > * + * {
  margin-top: 2px;
}

.param-name {
  font-size: 14px;
  font-weight: 500;
  color: var(--color-text-primary);
}

.param-hint {
  font-size: 12px;
  color: var(--color-text-secondary);
}

.param-control {
  display: flex;
  align-items: center;
  flex-shrink: 0;
}

.param-control > * + * {
  margin-left: var(--space-2);
}

.scene-params {
  margin-top: var(--space-4);
  padding: var(--space-3) var(--space-4);
  border: 1px solid var(--color-border);
  border-radius: var(--radius-md);
}

.scene-params__title {
  margin-bottom: var(--space-2);
  color: var(--color-text-primary);
  font-size: var(--font-size-sm);
  font-weight: 600;
}

.scene-params__row {
  padding: var(--space-2) 0;
  border-bottom: 1px dashed var(--color-border);
}

.scene-params__row:last-child {
  border-bottom: 0;
}

.scene-params__name {
  margin-bottom: var(--space-1);
  font-size: var(--font-size-sm);
  font-weight: 500;
}

.scene-params__controls,
.scene-params__control {
  display: flex;
  align-items: center;
}

.scene-params__controls {
  flex-wrap: wrap;
  gap: var(--space-2) var(--space-4);
}

@supports not (gap: 1px) {
  .scene-params__controls {
    margin-right: calc(-1 * var(--space-4, 16px));
    margin-bottom: calc(-1 * var(--space-2, 8px));
  }
  .scene-params__controls > * {
    margin-right: var(--space-4, 16px);
    margin-bottom: var(--space-2, 8px);
  }
}

.scene-params__label {
  width: 56px;
  margin-right: 6px;
  color: var(--color-text-secondary);
  font-size: var(--font-size-xs);
}

.param-control :deep(.el-input-number) {
  width: 120px;
}

.param-unit {
  font-size: 13px;
  color: var(--color-text-secondary);
  flex-shrink: 0;
}
</style>
