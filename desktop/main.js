const {app,BrowserWindow,Menu}=require('electron');
const path=require('path');
function createWindow(){
  const win=new BrowserWindow({width:1400,height:900,minWidth:900,minHeight:600,
    title:'VibeCut AI',backgroundColor:'#0c0e13',autoHideMenuBar:true,
    webPreferences:{contextIsolation:true}});
  win.loadFile(path.join(__dirname,'index.html'));
}
app.whenReady().then(function(){Menu.setApplicationMenu(null);createWindow();
  app.on('activate',function(){if(BrowserWindow.getAllWindows().length===0)createWindow()})});
app.on('window-all-closed',function(){if(process.platform!=='darwin')app.quit()});
