/* 社区版占位：所属模块已裁除，编辑器保存链路的类型解析存在；运行时不可达
   （isDocassistDoc 仅对中台来源文档为真，社区版不存在此类文档）。 */
export function finalizeDoc(_id: string): Promise<never> {
  return Promise.reject(new Error('该功能在社区版中不可用'))
}
