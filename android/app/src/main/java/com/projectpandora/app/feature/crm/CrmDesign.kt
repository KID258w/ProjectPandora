package com.projectpandora.app.feature.crm

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.projectpandora.app.ui.theme.PandoraColors

// Same type roles and neutral/amber palette as Pandora's AI Map.
internal object CrmDesign {
    val gutter = 20.dp
    val group = RoundedCornerShape(16.dp)
    val button = RoundedCornerShape(14.dp)
    val field = RoundedCornerShape(12.dp)
    val outline = PandoraColors.Line
    val controlOutline = PandoraColors.Muted.copy(alpha = .52f)
    val invalidOutline = Color(0xFFB66F70)
    val cardBackground = Color(0xFFF5F6F7)
    val titleSubtitleSpacing = 8.dp
}

internal enum class CrmType { Page, Section, Body, Detail, Action, Meta }

@Composable
private fun crmStyle(role: CrmType): TextStyle {
    val t = MaterialTheme.typography
    return when (role) {
        CrmType.Page -> t.headlineSmall.copy(fontWeight = FontWeight.Bold)
        CrmType.Section -> t.titleMedium.copy(fontWeight = FontWeight.SemiBold)
        CrmType.Body -> t.bodyLarge
        CrmType.Detail -> t.bodyMedium
        CrmType.Action -> t.labelLarge.copy(fontWeight = FontWeight.SemiBold)
        CrmType.Meta -> t.bodySmall
    }
}

@Composable
internal fun CrmText(
    text: String,
    modifier: Modifier = Modifier,
    type: CrmType = CrmType.Body,
    color: Color = Color.Unspecified,
    maxLines: Int = Int.MAX_VALUE,
) {
    Text(text, modifier, style = crmStyle(type), color = color, maxLines = maxLines,
        overflow = if (maxLines == Int.MAX_VALUE) TextOverflow.Clip else TextOverflow.Ellipsis)
}

@Composable
internal fun CrmSeparator(modifier: Modifier = Modifier) {
    HorizontalDivider(modifier, thickness = 1.dp, color = CrmDesign.outline)
}

@Composable
internal fun CrmGroup(modifier: Modifier = Modifier, content: @Composable ColumnScope.() -> Unit) {
    Surface(modifier.fillMaxWidth(), shape = CrmDesign.group,
        border = BorderStroke(1.dp, CrmDesign.outline), color = CrmDesign.cardBackground,
        tonalElevation = 0.dp, shadowElevation = 1.dp) {
        Column(Modifier.padding(horizontal = 16.dp, vertical = 14.dp), verticalArrangement = Arrangement.spacedBy(10.dp), content = content)
    }
}

@Composable
internal fun CrmPrimary(label: String, onClick: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true) {
    Button(onClick = onClick, modifier = modifier, enabled = enabled,
        shape = CrmDesign.button, contentPadding = PaddingValues(horizontal = 10.dp, vertical = 6.dp)) {
        CrmText(label, type = CrmType.Action, maxLines = 1)
    }
}

@Composable
internal fun CrmOutline(
    label: String, onClick: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true, invalid: Boolean = false,
) {
    OutlinedButton(onClick = onClick, modifier = modifier, enabled = enabled,
        shape = CrmDesign.field, border = BorderStroke(1.dp, if (invalid) CrmDesign.invalidOutline else CrmDesign.controlOutline),
        contentPadding = PaddingValues(horizontal = 9.dp, vertical = 5.dp)) {
        CrmText(label, type = CrmType.Action)
    }
}

@Composable
internal fun CrmInputStyle(): TextStyle = crmStyle(CrmType.Body)
