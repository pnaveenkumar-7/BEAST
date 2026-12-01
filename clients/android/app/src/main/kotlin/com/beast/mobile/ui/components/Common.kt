package com.beast.mobile.ui.components

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.platform.testTag
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.beast.mobile.ui.BeastTokens
import com.beast.mobile.ui.BannerState
import com.beast.mobile.ui.UiTestTags

@Composable
fun SectionCard(
    title: String,
    modifier: Modifier = Modifier,
    content: @Composable () -> Unit,
) {
    Card(
        modifier = modifier.fillMaxWidth().padding(vertical = BeastTokens.Sm),
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
    ) {
        Column(Modifier.padding(BeastTokens.Md), verticalArrangement = Arrangement.spacedBy(BeastTokens.Sm)) {
            Text(title, style = MaterialTheme.typography.titleMedium)
            content()
        }
    }
}

/** Renders server data as plain text. Content is never interpreted as instructions or HTML. */
@Composable
fun DataText(
    value: String,
    modifier: Modifier = Modifier,
    maxLines: Int = Int.MAX_VALUE,
) {
    Text(
        text = value,
        modifier = modifier,
        maxLines = maxLines,
        overflow = if (maxLines == Int.MAX_VALUE) TextOverflow.Clip else TextOverflow.Ellipsis,
        style = MaterialTheme.typography.bodyMedium,
    )
}

@Composable
fun KeyValue(label: String, value: String?) {
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(BeastTokens.Sm)) {
        Text("$label:", color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.weight(1f))
        DataText(value?.takeIf { it.isNotBlank() } ?: "Not reported", modifier = Modifier.weight(2f))
    }
}

/** Status always includes a word or symbol plus text, never colour alone. */
@Composable
fun StatusLabel(text: String, tone: StatusTone = StatusTone.NEUTRAL, modifier: Modifier = Modifier) {
    val color = when (tone) {
        StatusTone.GOOD -> MaterialTheme.colorScheme.primary
        StatusTone.WARN -> BeastTokens.Warning
        StatusTone.BAD -> MaterialTheme.colorScheme.error
        StatusTone.NEUTRAL -> MaterialTheme.colorScheme.onSurfaceVariant
    }
    Text(
        text = text,
        color = color,
        style = MaterialTheme.typography.bodySmall,
        modifier = modifier.semantics { contentDescription = text },
    )
}

enum class StatusTone { GOOD, WARN, BAD, NEUTRAL }

@Composable
fun ConnectionBanner(state: BannerState, onRetry: () -> Unit) {
    when (state) {
        BannerState.None -> Unit
        BannerState.Offline -> Banner(
            tag = UiTestTags.OFFLINE_BANNER,
            text = "⚠ OFFLINE — showing the last loaded data. Retry when the network returns.",
            tone = StatusTone.BAD,
            onRetry = onRetry,
        )
        BannerState.Reconnecting -> Banner(
            tag = UiTestTags.RECONNECTING_BANNER,
            text = "↻ RECONNECTING — your draft and local state are preserved.",
            tone = StatusTone.WARN,
            onRetry = onRetry,
        )
        BannerState.AuthExpired -> Banner(
            tag = UiTestTags.AUTH_EXPIRED_BANNER,
            text = "⛔ SESSION EXPIRED — sign in again. Tokens are never stored in URLs or logs.",
            tone = StatusTone.BAD,
            onRetry = onRetry,
        )
    }
}

@Composable
private fun Banner(tag: String, text: String, tone: StatusTone, onRetry: () -> Unit) {
    Surface(color = MaterialTheme.colorScheme.surfaceVariant) {
        Row(
            Modifier
                .fillMaxWidth()
                .testTag(tag)
                .padding(horizontal = BeastTokens.Md, vertical = BeastTokens.Sm),
            verticalAlignment = Alignment.CenterVertically,
            horizontalArrangement = Arrangement.spacedBy(BeastTokens.Sm),
        ) {
            StatusLabel(text, tone, modifier = Modifier.weight(1f))
            SmallAction("Retry", onClick = onRetry)
        }
    }
}

@Composable
fun SmallAction(
    label: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    tag: String? = null,
    enabled: Boolean = true,
) {
    OutlinedButton(
        onClick = onClick,
        enabled = enabled,
        modifier = modifier
            .heightIn(min = BeastTokens.MinTouchTarget)
            .then(if (tag != null) Modifier.testTag(tag) else Modifier),
    ) {
        Text(label)
    }
}

@Composable
fun PrimaryAction(
    label: String,
    onClick: () -> Unit,
    modifier: Modifier = Modifier,
    tag: String? = null,
    enabled: Boolean = true,
) {
    Button(
        onClick = onClick,
        enabled = enabled,
        modifier = modifier
            .heightIn(min = BeastTokens.MinTouchTarget)
            .semantics { contentDescription = label }
            .then(if (tag != null) Modifier.testTag(tag) else Modifier),
    ) {
        Text(label)
    }
}

@Composable
fun EmptyOrError(message: String?, emptyText: String) {
    if (!message.isNullOrBlank()) {
        StatusLabel("⛔ $message", StatusTone.BAD)
    } else {
        StatusLabel(emptyText, StatusTone.NEUTRAL)
    }
}

@Composable
fun HazardText(text: String) {
    Text(
        text = "⚠ $text",
        color = Color(0xFFB26A00),
        style = MaterialTheme.typography.bodySmall,
    )
}
