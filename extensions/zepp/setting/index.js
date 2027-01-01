AppSettingsPage({
  build(){
    return Section({},[
      Text({},['Use your own private HTTPS dashboard. Enter only a temporary AYAT watch ticket.']),
      TextInput({label:'HTTPS origin',settingsKey:'origin'}),
      TextInput({label:'Status ticket',settingsKey:'ticket'})
    ])
  }
})
