package io.github.hexamya.hexfpl.authlab;

import android.app.Activity;
import android.content.Intent;
import android.net.Uri;
import android.os.Bundle;
import android.graphics.Color;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.ScrollView;
import androidx.browser.customtabs.CustomTabsIntent;
import net.openid.appauth.AuthorizationException;
import net.openid.appauth.AuthorizationRequest;
import net.openid.appauth.AuthorizationResponse;
import net.openid.appauth.AuthorizationService;
import net.openid.appauth.AuthorizationServiceConfiguration;
import net.openid.appauth.ResponseTypeValues;
import net.openid.appauth.TokenResponse;
import net.openid.appauth.AuthState;
import java.util.Properties;

public class MainActivity extends Activity {
    private static final int AUTH=420;
    private static final String OFFICIAL="https://fantasy.premierleague.com/";
    private static final String REDIRECT="io.github.hexamya.hexfpl.authlab:/oauth2redirect";
    private TextView status;
    private Button signIn, browser, forget;
    private AuthorizationService service;
    private AuthState state;
    private Properties approved=new Properties();
    private boolean busy;

    @Override public void onCreate(Bundle bundle) {
        super.onCreate(bundle);
        service=new AuthorizationService(this);
        try (var in=getAssets().open("approved-oauth.properties")) { approved.load(in); }
        catch(Exception ignored) { approved.clear(); }
        ScrollView scroll=new ScrollView(this);
        LinearLayout layout=new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        int pad=(int)(24*getResources().getDisplayMetrics().density);
        layout.setPadding(pad,pad,pad,pad);
        layout.setBackgroundColor(Color.rgb(20,25,38));
        scroll.addView(layout);
        TextView title=new TextView(this);
        title.setText("HexFPL Manager");
        title.setTextSize(28);
        title.setTextColor(Color.WHITE);
        layout.addView(title);
        status=new TextView(this);
        status.setTextColor(Color.WHITE);
        status.setTextSize(16);
        status.setPadding(0,pad,0,pad);
        layout.addView(status);
        signIn=button(layout,"Connect with FPL",v->authorize());
        browser=button(layout,"Open official FPL",v->openOfficial());
        forget=button(layout,"Forget local connection",v->{
            if(busy)return;
            try { new SessionVault(this).clear();state=null;show("Local connection removed. Browser login is separate."); }
            catch(Exception e){show("Unable to clear local connection.");}
        });
        setContentView(scroll);
        try {
            String json=new SessionVault(this).load();
            if(json!=null&&configured()){
                state=AuthState.jsonDeserialize(json);
                if(state.getLastAuthorizationResponse()==null ||
                   !approved.getProperty("client_id").equals(state.getLastAuthorizationResponse().request.clientId)){
                    new SessionVault(this).clear();state=null;
                }
            }
            if(state!=null&&state.isAuthorized()) refresh();
            else show(configured()?"Ready for approved FPL authorization.":"Browser mode. Official FPL can retain its own login; this app does not yet have an approved native OAuth client.");
        } catch(Exception e){state=null;show("Local session unavailable. Connect again when approved OAuth is configured.");}
    }

    private Button button(LinearLayout layout,String label,View.OnClickListener click){
        Button b=new Button(this);b.setText(label);b.setOnClickListener(click);layout.addView(b);return b;
    }

    private boolean configured(){
        String id=approved.getProperty("client_id","");
        return approved.getProperty("provider_approved","false").equals("true") &&
               !id.isBlank() &&
               REDIRECT.equals(approved.getProperty("redirect_uri")) &&
               endpoint(approved.getProperty("authorization_endpoint","")) &&
               endpoint(approved.getProperty("token_endpoint","")) &&
               !approved.getProperty("scope","").isBlank();
    }

    private boolean endpoint(String raw){
        Uri u=Uri.parse(raw);
        return "https".equals(u.getScheme()) && "account.premierleague.com".equals(u.getHost())
                && u.getUserInfo()==null && u.getPort()==-1 && u.getQuery()==null
                && u.getFragment()==null && u.getPath()!=null && u.getPath().startsWith("/");
    }

    private void show(String message){
        status.setText(message);
        signIn.setEnabled(configured()&&!busy);
        browser.setEnabled(!busy);
        forget.setEnabled(!busy);
    }

    private void openOfficial(){
        try {
            new CustomTabsIntent.Builder().setShowTitle(true).build().launchUrl(this,Uri.parse(OFFICIAL));
            show("Official browser opened. Close the tab to return. The browser session is not a native account connection.");
        } catch(Exception e){show("No compatible browser available.");}
    }

    private void authorize(){
        if(!configured()||busy)return;
        try {
            AuthorizationServiceConfiguration config=new AuthorizationServiceConfiguration(
                Uri.parse(approved.getProperty("authorization_endpoint")),
                Uri.parse(approved.getProperty("token_endpoint")));
            AuthorizationRequest request=new AuthorizationRequest.Builder(config,
                approved.getProperty("client_id"),ResponseTypeValues.CODE,Uri.parse(REDIRECT))
                .setScope(approved.getProperty("scope")).build();
            busy=true;show("Continue in the official browser.");
            startActivityForResult(service.getAuthorizationRequestIntent(request),AUTH);
        } catch(Exception e){busy=false;show("Unable to start approved authorization.");}
    }

    @Override protected void onActivityResult(int request,int result,Intent data){
        super.onActivityResult(request,result,data);
        if(request!=AUTH)return;
        if(data==null||!configured()){busy=false;show("Sign-in cancelled or unavailable.");return;}
        AuthorizationResponse response=AuthorizationResponse.fromIntent(data);
        AuthorizationException error=AuthorizationException.fromIntent(data);
        if(response==null||error!=null||response.authorizationCode==null||
           !approved.getProperty("client_id").equals(response.request.clientId)||
           !REDIRECT.equals(response.request.redirectUri.toString())||
           !endpoint(response.request.configuration.tokenEndpoint.toString())||
           !approved.getProperty("token_endpoint").equals(response.request.configuration.tokenEndpoint.toString())){
            busy=false;show("Authorization did not complete. No session stored.");return;
        }
        state=new AuthState(response,null);
        service.performTokenRequest(response.createTokenExchangeRequest(),(TokenResponse token,AuthorizationException ex)->{
            busy=false;
            if(token==null||ex!=null){state=null;show("Token exchange failed. No session stored.");return;}
            state.update(token,null);
            persist();
        });
    }

    private void persist(){
        try {
            if(state==null||!state.isAuthorized()||state.getRefreshToken()==null)
                throw new IllegalStateException();
            new SessionVault(this).save(state.jsonSerializeString());
            show("OAuth session stored on this device. FPL API access is not yet verified.");
        }catch(Exception e){
            state=null;
            try{new SessionVault(this).clear();}catch(Exception ignored){}
            show("No renewable local session. Sign in again.");
        }
    }

    private void refresh(){
        if(busy||state==null)return;
        busy=true;show("Checking saved session…");
        try {
            // Delete the disk copy first: a rotating refresh grant may become invalid.
            new SessionVault(this).clear();
            state.performActionWithFreshTokens(service,(access,id,error)->{
                busy=false;
                if(access==null||error!=null){state=null;show("Session unavailable. Sign in again.");return;}
                persist();
            });
        }catch(Exception e){busy=false;state=null;show("Session unavailable. Sign in again.");}
    }
    @Override protected void onDestroy(){service.dispose();super.onDestroy();}
}
