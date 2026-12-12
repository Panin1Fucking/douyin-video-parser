const { apiBase } = require('../../config')
Page({
  data: { text: '', busy: false, saving: false, error: '', video: null },
  onInput(e) { this.setData({ text: e.detail.value }) },
  parse() {
    if (this.data.busy || this.data.saving) return
    if (!this.data.text.trim()) return this.setData({ error: '请先粘贴抖音分享链接' })
    this.setData({ busy: true, error: '', video: null })
    wx.request({
      url: apiBase + '/api/parse', method: 'POST', timeout: 120000,
      data: { text: this.data.text },
      success: res => {
        if (res.statusCode !== 200 || !res.data.video) {
          this.setData({ error: res.data.error || '解析失败，请稍后再试' })
        } else {
          this.setData({ video: { title: res.data.video.title, url: apiBase + res.data.video.path } })
        }
      },
      fail: () => this.setData({ error: '连接失败，请检查后端地址、服务状态和合法域名配置' }),
      complete: () => this.setData({ busy: false })
    })
  },
  save() {
    if (!this.data.video || this.data.saving || this.data.busy) return
    this.setData({ saving: true, error: '' })
    wx.downloadFile({
      url: this.data.video.url, timeout: 120000,
      success: res => {
        if (res.statusCode !== 200) {
          this.setData({ saving: false, error: '视频已过期或下载失败，请重新解析' }); return
        }
        wx.saveVideoToPhotosAlbum({
          filePath: res.tempFilePath,
          success: () => wx.showToast({ title: '已保存到相册' }),
          fail: err => {
            this.setData({ error: '保存失败，请检查相册权限与设备可用空间' })
            if (/auth deny|auth denied|authorize/i.test(err.errMsg || '')) {
              wx.showModal({ title: '需要相册权限', content: '请在设置中允许保存到相册。', success: r => { if (r.confirm) wx.openSetting({}) } })
            }
          },
          complete: () => this.setData({ saving: false })
        })
      },
      fail: () => this.setData({ saving: false, error: '下载失败，请重新解析后再试' })
    })
  }
})
