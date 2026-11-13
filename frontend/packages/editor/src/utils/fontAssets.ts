/**
 * 社区版：不含商业字体文件（版权限制），URL 全部置空——url('') 加载失败时
 * 浏览器回退同名字体族（系统字体），功能不受影响。
 *
 * 部署方放置授权字体：将字体文件放入 frontend/packages/editor/src/assets/fonts/ 并恢复本文件的
 * 静态导入（写法见仓库同路径主实现（packages/editor/src/utils/fontAssets.ts）），重新构建即可；界面字体清单见
 * frontend/public/fonts/README.md。
 */
export const GOV_FONT_ASSETS = {
  xiaoBiaoSong: '',
  hei: '',
  kai: '',
  fangSong: '',
}
