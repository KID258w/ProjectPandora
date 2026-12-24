package com.projectpandora.app.core.network

import com.google.gson.JsonObject
import okhttp3.RequestBody
import okhttp3.ResponseBody
import retrofit2.Response
import retrofit2.http.Body
import retrofit2.http.HeaderMap
import retrofit2.http.POST
import retrofit2.http.PUT
import retrofit2.http.Streaming
import retrofit2.http.Url

/** Separate streaming transport keeps SSE responses out of the JSON converter. */
interface AiStreamingApi {
    @Streaming
    @POST
    suspend fun send(@Url path: String, @Body body: JsonObject): Response<ResponseBody>

    @Streaming
    @POST
    suspend fun regenerate(@Url path: String): Response<ResponseBody>
}

/** Uses a plain client: a pre-signed object-storage URL must never receive the app bearer token. */
interface AiAttachmentUploadApi {
    @PUT
    suspend fun put(
        @Url url: String,
        @HeaderMap headers: Map<String, String>,
        @Body body: RequestBody,
    ): Response<ResponseBody>
}
