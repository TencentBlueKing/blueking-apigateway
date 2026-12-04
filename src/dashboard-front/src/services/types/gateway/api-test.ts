/** /gateways/{gateway_id}/tests/histories/ [GET] */
export interface IGatewaysTestsHistoriesListQuery {
  /** Number of results to return per page. */
  limit?: number
  /** The initial index from which to return the results. */
  offset?: number
  /** 资源名称（模糊匹配） */
  resource_name?: string
  /**
   * 开始时间（Unix 秒）。后端直接按整数解析，非整数会导致服务端报错；
   * 只有起止都传才过滤，闭区间 created_time ∈ [time_start, time_end]
   */
  time_start?: number
  /** 结束时间（Unix 秒） */
  time_end?: number
}

// POST /gateways/{gateway_id}/tests/
export interface IAPITestInputSLZ {
  stage_id: number
  resource_id: number
  method: string
  subpath?: string
  headers: Record<string, string>
  path_params: Record<string, string>
  query_params: Record<string, string>
  body?: string
  use_test_app: boolean
  use_user_from_cookies?: boolean
  authorization?: IAPITestAuthorization | null
}

export interface IAPITestAuthorization {
  bk_app_code?: string
  bk_app_secret?: string
  bk_ticket?: string
  bk_token?: string
}

/**
 * POST /gateways/{gateway_id}/tests/
 */
export interface IAPITestOutput {
  status_code: number
  proxy_time: number
  size: number | string
  body: string
  curl?: string
  headers: {
    [key: string]: string | null
  }
}

/** 调试历史中持久化的请求体快照（兼容历史空对象记录） */
export interface IAPIDebugHistoryRequest {
  request_url?: string | null
  request_method?: string
  type?: string
  path_params?: Record<string, string>
  query_params?: Record<string, string>
  body?: string | null
  headers?: Record<string, string>
  subpath?: string | null
  use_test_app?: boolean
  use_user_from_cookies?: boolean
  spec_version?: number | null
}

/** 调试历史中持久化的响应体快照 */
export interface IAPIDebugHistoryResponse {
  data?: IAPITestOutput | null
  spec_version?: number | null
  error?: string | null
}

/**
 * GET /gateways/{gateway_id}/tests/histories/
 */
export interface IAPIDebugHistoriesListOutput {
  id: number
  created_time: string | null
  gateway_id: number
  resource_name: string
  request: IAPIDebugHistoryRequest
  response: IAPIDebugHistoryResponse
}

/**
 * GET /gateways/{gateway_id}/tests/histories/{id}/
 */
export type IAPIDebugHistoriesRetrieveOutput = IAPIDebugHistoriesListOutput;
