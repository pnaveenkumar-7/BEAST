package com.beast.mobile.ui.screens

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.input.ImeAction
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import com.beast.mobile.ui.BannerState
import com.beast.mobile.ui.BeastTokens
import com.beast.mobile.ui.R1UiState
import com.beast.mobile.ui.ServerUrlPolicy
import com.beast.mobile.ui.UiActions
import com.beast.mobile.ui.UiTestTags
import com.beast.mobile.ui.components.ConnectionBanner
import com.beast.mobile.ui.components.DataText
import com.beast.mobile.ui.components.PrimaryAction
import com.beast.mobile.ui.components.SectionCard
import com.beast.mobile.ui.components.StatusLabel
import com.beast.mobile.ui.components.StatusTone

@Composable
fun SignInScreen(
    state: R1UiState,
    actions: UiActions,
    modifier: Modifier = Modifier,
) {
    var username by rememberSaveable { mutableStateOf("") }
    // Passwords are transient composition state; they must never enter saved instance state.
    var password by remember { mutableStateOf("") }
    val urlCheck = ServerUrlPolicy.check(state.baseUrlDraft)

    Column(
        modifier = modifier
            .fillMaxSize()
            .verticalScroll(rememberScrollState())
            .padding(BeastTokens.Md)
            .testTag(UiTestTags.SIGN_IN),
        verticalArrangement = Arrangement.spacedBy(BeastTokens.Sm),
    ) {
        Text("Sign in to BEAST", style = MaterialTheme.typography.titleLarge)
        ConnectionBanner(state.banner, actions::retry)

        if (state.banner is BannerState.AuthExpired) {
            StatusLabel(
                text = "Your session expired. The server is the only authority for access; sign in again.",
                tone = StatusTone.BAD,
            )
        }

        SectionCard(title = "Connection security") {
            DataText(urlCheck.explanation)
            DataText("Server URL: ${state.baseUrlDraft}")
            StatusLabel(
                text = if (urlCheck.localDevelopment) "⚠ LOCAL DEVELOPMENT — do not use real credentials here" else "✓ HTTPS validation active",
                tone = if (urlCheck.localDevelopment) StatusTone.WARN else StatusTone.GOOD,
            )
            DataText("Access tokens stay in Android Keystore-backed storage. They are never placed in URLs or logs.")
        }

        OutlinedTextField(
            value = username,
            onValueChange = { username = it },
            label = { Text("Username") },
            singleLine = true,
            keyboardOptions = KeyboardOptions(imeAction = ImeAction.Next),
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = BeastTokens.MinTouchTarget)
                .testTag(UiTestTags.USERNAME)
                .semantics { contentDescription = "Username" },
        )
        OutlinedTextField(
            value = password,
            onValueChange = { password = it },
            label = { Text("Password") },
            singleLine = true,
            visualTransformation = PasswordVisualTransformation(),
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Password, imeAction = ImeAction.Done),
            modifier = Modifier
                .fillMaxWidth()
                .heightIn(min = BeastTokens.MinTouchTarget)
                .testTag(UiTestTags.PASSWORD)
                .semantics { contentDescription = "Password" },
        )

        if (!state.message.isNullOrBlank()) {
            StatusLabel("⛔ ${state.message}", StatusTone.BAD)
        }

        PrimaryAction(
            label = if (state.isBusy) "Signing in…" else "Sign in",
            onClick = {
                actions.signIn(username.trim(), password)
                password = ""
            },
            modifier = Modifier.fillMaxWidth(),
            tag = UiTestTags.SIGN_IN_SUBMIT,
            enabled = !state.isBusy && urlCheck.isValid,
        )

        Spacer(Modifier.heightIn(min = BeastTokens.Sm))
        DataText("Sessions expire on the server. When that happens BEAST clears the local token and asks you to sign in again.")
    }
}
